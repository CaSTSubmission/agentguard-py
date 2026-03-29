#!/usr/bin/env python3
"""
AgentGuard CLI - Command Line Interface
管理 AgentGuard daemon 和安全操作
"""

import os
import sys
import json
import time
import signal
import subprocess
import argparse
from pathlib import Path
from typing import Optional

import yaml
import httpx


# 默认配置
DEFAULT_CONFIG_DIR = Path.home() / ".agentguard-py"
DEFAULT_API_PORT = 19820
DEFAULT_WEB_PORT = 19821


class AgentGuardCLI:
    """AgentGuard CLI 工具"""
    
    def __init__(self, config_dir: Optional[Path] = None):
        self.config_dir = config_dir or DEFAULT_CONFIG_DIR
        self.config_file = self.config_dir / "config.yaml"
        self.pid_file = self.config_dir / "daemon.pid"
        self.api_url = f"http://127.0.0.1:{DEFAULT_API_PORT}"
    
    def _get_pid(self) -> Optional[int]:
        """获取 daemon PID"""
        if self.pid_file.exists():
            try:
                return int(self.pid_file.read_text().strip())
            except ValueError:
                return None
        return None
    
    def _is_running(self) -> bool:
        """检查 daemon 是否运行"""
        pid = self._get_pid()
        if pid:
            try:
                os.kill(pid, 0)  # 检查进程是否存在
                return True
            except OSError:
                return False
        return False
    
    def _check_api(self) -> bool:
        """检查 API 是否响应"""
        try:
            resp = httpx.get(f"{self.api_url}/", timeout=2.0)
            return resp.status_code == 200
        except Exception:
            return False
    
    def start(self):
        """启动 daemon"""
        if self._check_api():
            print("✅ AgentGuard daemon 已经在运行")
            return
        
        print("🚀 启动 AgentGuard daemon...")
        
        # 确保配置目录存在
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # 启动 uvicorn
        import uvicorn
        from agentguard.api import create_app
        
        # 写入 PID
        pid = os.getpid()
        self.pid_file.write_text(str(pid))
        
        # 启动服务
        config_path = self.config_dir / "config.yaml"
        rules_path = self.config_dir / "rules.yaml"
        
        app = create_app(
            config_path=str(config_path) if config_path.exists() else None,
            rules_path=str(rules_path) if rules_path.exists() else None,
        )
        
        print(f"📡 API Server: http://127.0.0.1:{DEFAULT_API_PORT}")
        print(f"🌐 Dashboard: http://127.0.0.1:{DEFAULT_API_PORT}/")
        print("按 Ctrl+C 停止")
        
        try:
            uvicorn.run(
                app,
                host="127.0.0.1",
                port=DEFAULT_API_PORT,
                log_level="info",
            )
        finally:
            if self.pid_file.exists():
                self.pid_file.unlink()
    
    def stop(self):
        """停止 daemon"""
        pid = self._get_pid()
        if not pid:
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            os.kill(pid, signal.SIGTERM)
            print("🛑 AgentGuard daemon 已停止")
        except OSError:
            print("⚠️  进程不存在")
        
        if self.pid_file.exists():
            self.pid_file.unlink()
    
    def status(self):
        """显示状态"""
        print("🛡️  AgentGuard 安全引擎\n")
        
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未响应")
            print(f"\n  启动: agentguard daemon start")
            return
        
        try:
            resp = httpx.get(f"{self.api_url}/status", timeout=5.0)
            data = resp.json()
            
            # Panic 状态
            panic = data.get("panic", {})
            state = panic.get("state", "unknown")
            state_emoji = "🔴" if state == "panic" else "🟢"
            print(f"  状态:   {state_emoji} {state}")
            
            # 审批队列
            approval = data.get("approval", {})
            print(f"  待审批: {approval.get('pending', 0)}")
            print(f"  已批准: {approval.get('approved', 0)}")
            print(f"  已拒绝: {approval.get('denied', 0)}")
            
            # 审计统计
            audit = data.get("audit", {})
            print(f"\n  📊 审计统计 ({audit.get('hours', 24)}小时)")
            print(f"  总操作: {audit.get('total_operations', 0)}")
            print(f"  已拦截: {audit.get('denied_count', 0)}")
            
        except Exception as e:
            print(f"❌ 获取状态失败: {e}")
    
    def panic(self, reason: str = ""):
        """触发紧急暂停"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/panic",
                json={"reason": reason or "CLI 触发", "trigger": "cli"},
                timeout=5.0,
            )
            data = resp.json()
            print(f"🚨 PANIC 已触发！所有 Agent 操作已被拦截。")
            print(f"   原因: {data.get('record', {}).get('reason', '未知')}")
        except Exception as e:
            print(f"❌ 触发 Panic 失败: {e}")
    
    def resume(self, reason: str = ""):
        """恢复正常运行"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/resume",
                json={"resolved_by": "cli", "reason": reason},
                timeout=5.0,
            )
            data = resp.json()
            print(f"✅ AgentGuard 已恢复正常运行")
        except Exception as e:
            print(f"❌ 恢复失败: {e}")
    
    def check_command(self, command: str):
        """检查命令"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/check/command",
                json={"command": command},
                timeout=5.0,
            )
            data = resp.json()
            
            if data.get("allowed"):
                print(f"✅ 允许: {data.get('reason', '')}")
            else:
                print(f"🚫 拒绝: {data.get('reason', '')}")
                if data.get("pattern"):
                    print(f"   匹配规则: {data.get('pattern')}")
        except Exception as e:
            print(f"❌ 检查失败: {e}")
    
    def check_file(self, path: str, operation: str = "read"):
        """检查文件路径"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/check/file",
                json={"path": path, "operation": operation},
                timeout=5.0,
            )
            data = resp.json()
            
            if data.get("allowed"):
                print(f"✅ 允许: {data.get('reason', '')}")
            else:
                print(f"🚫 拒绝: {data.get('reason', '')}")
        except Exception as e:
            print(f"❌ 检查失败: {e}")
    
    def sanitize(self, text: str):
        """脱敏文本"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/sanitize",
                json={"text": text},
                timeout=5.0,
            )
            data = resp.json()
            print(f"📝 脱敏结果:\n{data.get('sanitized', '')}")
        except Exception as e:
            print(f"❌ 脱敏失败: {e}")
    
    def show_approvals(self):
        """显示待审批列表"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.get(f"{self.api_url}/approval/pending", timeout=5.0)
            data = resp.json()
            
            requests = data.get("requests", [])
            if not requests:
                print("✅ 没有待审批的操作")
                return
            
            print(f"📋 待审批列表 ({len(requests)} 项):\n")
            for req in requests:
                print(f"  [{req['id']}] {req['approval_type']}: {req['operation']}")
                print(f"      原因: {req['reason']}")
                print()
        except Exception as e:
            print(f"❌ 获取失败: {e}")
    
    def approve(self, request_id: str, reason: str = ""):
        """批准请求"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/approval/approve",
                json={"request_id": request_id, "resolved_by": "cli", "reason": reason},
                timeout=5.0,
            )
            data = resp.json()
            print(f"✅ 已批准: {request_id}")
        except Exception as e:
            print(f"❌ 批准失败: {e}")
    
    def deny(self, request_id: str, reason: str = ""):
        """拒绝请求"""
        if not self._check_api():
            print("⚠️  AgentGuard daemon 未运行")
            return
        
        try:
            resp = httpx.post(
                f"{self.api_url}/approval/deny",
                json={"request_id": request_id, "resolved_by": "cli", "reason": reason},
                timeout=5.0,
            )
            data = resp.json()
            print(f"🚫 已拒绝: {request_id}")
        except Exception as e:
            print(f"❌ 拒绝失败: {e}")
    
    def init(self):
        """初始化配置目录，复制默认配置文件"""
        import shutil
        
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # Find project config directory
        project_root = Path(__file__).parent.parent
        src_config = project_root / "config" / "config.yaml"
        src_rules = project_root / "config" / "rules.yaml"
        
        dst_config = self.config_dir / "config.yaml"
        dst_rules = self.config_dir / "rules.yaml"
        
        copied = []
        skipped = []
        
        for src, dst in [(src_config, dst_config), (src_rules, dst_rules)]:
            if dst.exists():
                skipped.append(dst.name)
            elif src.exists():
                shutil.copy2(src, dst)
                copied.append(dst.name)
            else:
                print(f"⚠️  Source not found: {src}")
        
        if copied:
            print(f"✅ Initialized: {', '.join(copied)} → {self.config_dir}")
        if skipped:
            print(f"ℹ️  Already exists (skipped): {', '.join(skipped)}")
        
        print(f"\n📂 Config dir: {self.config_dir}")
        print(f"   Edit {self.config_dir}/rules.yaml to customize security rules.")


def main():
    """CLI 入口"""
    parser = argparse.ArgumentParser(
        description="🛡️ AgentGuard - AI Agent Security Framework",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    subparsers = parser.add_subparsers(dest="command", help="可用命令")
    
    # daemon 子命令
    daemon_parser = subparsers.add_parser("daemon", help="管理 Daemon 进程")
    daemon_parser.add_argument("action", choices=["start", "stop", "status"], help="操作")
    
    # panic 子命令
    panic_parser = subparsers.add_parser("panic", help="🚨 紧急暂停")
    panic_parser.add_argument("--reason", "-r", default="", help="原因")
    
    # resume 子命令
    resume_parser = subparsers.add_parser("resume", help="恢复正常运行")
    resume_parser.add_argument("--reason", "-r", default="", help="原因")
    
    # status 子命令
    subparsers.add_parser("status", help="查看状态")
    
    # check 子命令
    check_parser = subparsers.add_parser("check", help="安全检查")
    check_parser.add_argument("type", choices=["command", "file", "network"], help="检查类型")
    check_parser.add_argument("target", help="检查目标")
    check_parser.add_argument("--operation", "-o", default="read", help="文件操作类型")
    
    # sanitize 子命令
    sanitize_parser = subparsers.add_parser("sanitize", help="敏感信息脱敏")
    sanitize_parser.add_argument("text", help="需要脱敏的文本")
    
    # approval 子命令
    approval_parser = subparsers.add_parser("approval", help="审批管理")
    approval_parser.add_argument("action", choices=["list", "approve", "deny"], help="操作")
    approval_parser.add_argument("--id", "-i", help="请求 ID")
    approval_parser.add_argument("--reason", "-r", default="", help="原因")
    
    # init
    subparsers.add_parser("init", help="初始化配置目录（复制默认配置）")
    
    # version
    subparsers.add_parser("version", help="版本信息")
    
    args = parser.parse_args()
    
    cli = AgentGuardCLI()
    
    if args.command == "daemon":
        if args.action == "start":
            cli.start()
        elif args.action == "stop":
            cli.stop()
        elif args.action == "status":
            cli.status()
    
    elif args.command == "panic":
        cli.panic(args.reason)
    
    elif args.command == "resume":
        cli.resume(args.reason)
    
    elif args.command == "status":
        cli.status()
    
    elif args.command == "check":
        if args.type == "command":
            cli.check_command(args.target)
        elif args.type == "file":
            cli.check_file(args.target, args.operation)
        elif args.type == "network":
            print("网络检查暂未实现")
    
    elif args.command == "sanitize":
        cli.sanitize(args.text)
    
    elif args.command == "approval":
        if args.action == "list":
            cli.show_approvals()
        elif args.action == "approve":
            if not args.id:
                print("❌ 请指定请求 ID: --id <id>")
                sys.exit(1)
            cli.approve(args.id, args.reason)
        elif args.action == "deny":
            if not args.id:
                print("❌ 请指定请求 ID: --id <id>")
                sys.exit(1)
            cli.deny(args.id, args.reason)
    
    elif args.command == "init":
        cli.init()
    
    elif args.command == "version":
        from agentguard import __version__
        print(f"AgentGuard v{__version__}")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()