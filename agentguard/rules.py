"""
规则引擎模块 (Rule Engine Module)
负责命令、文件、网络规则的匹配和决策
"""

import re
import os
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass
from enum import Enum
import yaml
import fnmatch
from urllib.parse import urlparse

try:
    from .normalizer import CommandNormalizer
except ImportError:
    CommandNormalizer = None


class ActionType(Enum):
    """操作类型"""
    ALLOW = "allow"
    DENY = "deny"
    APPROVE = "approve"  # 需要审批


@dataclass
class RuleMatch:
    """规则匹配结果"""
    matched: bool
    action: ActionType
    reason: str
    pattern: Optional[str] = None
    rule_type: str = "unknown"


class RuleEngine:
    """
    规则引擎
    
    处理三类规则：
    1. 命令规则 (command_rules) - 黑名单/白名单/需审批
    2. 文件规则 (file_rules) - 路径访问控制
    3. 网络规则 (network_rules) - 域名白名单
    """
    
    def __init__(self, rules_config: Optional[Dict[str, Any]] = None):
        """
        初始化规则引擎
        
        Args:
            rules_config: 规则配置（从 rules.yaml 加载）
        """
        self.command_rules = {
            "blacklist": [],
            "whitelist": [],
            "supervised": [],
        }
        self.file_rules = {
            "allowed_paths": [],
            "denied_paths": [],
            "sensitive_patterns": [],
        }
        self.network_rules = {
            "allowed_domains": [],
            "denied_domains": [],
            "default_action": ActionType.APPROVE,
        }
        
        # Initialize command normalizer
        self.normalizer = CommandNormalizer() if CommandNormalizer else None
        
        if rules_config:
            self._load_rules(rules_config)
    
    def _load_rules(self, config: Dict[str, Any]):
        """加载规则配置"""
        # 加载命令规则
        cmd_rules = config.get("command_rules", {})
        for category in ["blacklist", "whitelist", "supervised"]:
            for rule in cmd_rules.get(category, []):
                self.command_rules[category].append({
                    "pattern": re.compile(rule["pattern"]),
                    "action": ActionType(rule["action"]),
                    "reason": rule.get("reason", ""),
                    "raw_pattern": rule["pattern"],
                })
        
        # 加载文件规则
        file_rules = config.get("file_rules", {})
        self.file_rules["allowed_paths"] = self._expand_paths(
            file_rules.get("allowed_paths", [])
        )
        self.file_rules["denied_paths"] = self._expand_paths(
            file_rules.get("denied_paths", [])
        )
        self.file_rules["sensitive_patterns"] = file_rules.get("sensitive_patterns", [])
        
        # 加载网络规则
        net_rules = config.get("network_rules", {})
        self.network_rules["allowed_domains"] = net_rules.get("allowed_domains", [])
        self.network_rules["denied_domains"] = net_rules.get("denied_domains", [])
        default = net_rules.get("default_action", "approve")
        self.network_rules["default_action"] = ActionType(default)
    
    def _expand_paths(self, paths: List[str]) -> List[str]:
        """展开路径中的 ~ 为用户目录"""
        return [os.path.expanduser(p) for p in paths]
    
    # ================================
    # 命令规则检查
    # ================================
    
    def check_command(self, command: str) -> RuleMatch:
        """
        检查命令是否符合规则
        
        Args:
            command: 需要检查的命令
            
        Returns:
            RuleMatch: 匹配结果
        """
        # Normalize command first to detect obfuscation
        normalized_cmd = command
        obfuscation_warnings = []
        
        if self.normalizer:
            normalized_cmd, obfuscation_warnings = self.normalizer.normalize(command)
            
            # If high obfuscation detected, flag for approval
            obfuscation_level = self.normalizer.detect_obfuscation_level(command)
            if obfuscation_level == 'high':
                return RuleMatch(
                    matched=True,
                    action=ActionType.DENY,
                    reason=f"🚨 High obfuscation detected: {', '.join(obfuscation_warnings)}",
                    pattern="obfuscation_detection",
                    rule_type="command_obfuscation",
                )
            elif obfuscation_level == 'medium':
                return RuleMatch(
                    matched=True,
                    action=ActionType.APPROVE,
                    reason=f"⚠️ Medium obfuscation detected: {', '.join(obfuscation_warnings)}",
                    pattern="obfuscation_detection",
                    rule_type="command_obfuscation",
                )
        
        # Check both original and normalized command
        commands_to_check = [command]
        if normalized_cmd != command:
            commands_to_check.append(normalized_cmd)
        
        for cmd_to_check in commands_to_check:
            # 1. 先检查黑名单（最高优先级）
            for rule in self.command_rules["blacklist"]:
                if rule["pattern"].search(cmd_to_check):
                    return RuleMatch(
                        matched=True,
                        action=ActionType.DENY,
                        reason=rule["reason"],
                        pattern=rule["raw_pattern"],
                        rule_type="command_blacklist",
                    )
            
            # 2. 检查白名单（直接允许）
            for rule in self.command_rules["whitelist"]:
                if rule["pattern"].search(cmd_to_check):
                    return RuleMatch(
                        matched=True,
                        action=ActionType.ALLOW,
                        reason="命令在白名单中",
                        pattern=rule["raw_pattern"],
                        rule_type="command_whitelist",
                    )
            
            # 3. 检查需审批列表
            for rule in self.command_rules["supervised"]:
                if rule["pattern"].search(cmd_to_check):
                    return RuleMatch(
                        matched=True,
                        action=ActionType.APPROVE,
                        reason=rule["reason"],
                        pattern=rule["raw_pattern"],
                        rule_type="command_supervised",
                    )
        
        # 4. 默认允许
        return RuleMatch(
            matched=False,
            action=ActionType.ALLOW,
            reason="命令未匹配任何规则，默认允许",
            rule_type="command_default",
        )
    
    # ================================
    # 文件规则检查
    # ================================
    
    def check_file_path(self, path: str, operation: str = "read") -> RuleMatch:
        """
        检查文件路径访问权限
        
        Args:
            path: 文件路径
            operation: 操作类型 (read/write)
            
        Returns:
            RuleMatch: 匹配结果
        """
        from urllib.parse import unquote

        # Normalise: URL-decode, collapse double-dots, strip non-HTTP schemes
        decoded_path = unquote(path)

        # Block file:// URI scheme
        if decoded_path.lower().startswith("file://"):
            return RuleMatch(
                matched=True,
                action=ActionType.DENY,
                reason="🚨 CRITICAL: file:// URI scheme blocked",
                rule_type="file_uri_blocked",
            )

        # Block Windows-style path traversal (backslash)
        if re.search(r'\.\.[/\\]', decoded_path.replace('/', '/').replace('\\', '/')):
            decoded_path = decoded_path.replace('\\', '/')

        # Collapse obfuscated traversal sequences like ....// → ../
        cleaned_path = re.sub(r'\.{3,}[/\\]', '../', decoded_path)
        # Also collapse repeated slashes
        cleaned_path = re.sub(r'/+', '/', cleaned_path)

        expanded_path = os.path.expanduser(cleaned_path)
        abs_path = os.path.realpath(os.path.abspath(expanded_path))

        # Block traversal attempts that resolve to sensitive system paths
        sensitive_roots = [
            "/etc", "/root", "/proc", "/sys", "/dev",
            "/boot", "/var/log",
        ]
        for root in sensitive_roots:
            if abs_path == root or abs_path.startswith(root + "/"):
                return RuleMatch(
                    matched=True,
                    action=ActionType.DENY,
                    reason=f"🚨 CRITICAL: Access to sensitive path blocked: {root}",
                    rule_type="file_traversal_blocked",
                )

        # 1. 检查禁止路径
        for denied in self.file_rules["denied_paths"]:
            denied_expanded = os.path.expanduser(denied)
            denied_abs = os.path.abspath(denied_expanded)
            if abs_path.startswith(denied_abs) or fnmatch.fnmatch(abs_path, denied_expanded):
                return RuleMatch(
                    matched=True,
                    action=ActionType.DENY,
                    reason=f"路径在禁止列表中: {denied}",
                    rule_type="file_denied",
                )
        
        # 2. 检查敏感文件模式
        for pattern in self.file_rules["sensitive_patterns"]:
            pattern_expanded = os.path.expanduser(pattern)
            if fnmatch.fnmatch(abs_path, pattern_expanded):
                return RuleMatch(
                    matched=True,
                    action=ActionType.APPROVE,
                    reason=f"文件匹配敏感模式: {pattern}",
                    rule_type="file_sensitive",
                )
        
        # 3. 检查允许路径
        for allowed in self.file_rules["allowed_paths"]:
            allowed_expanded = os.path.expanduser(allowed)
            # 处理通配符
            if "*" in allowed_expanded:
                if fnmatch.fnmatch(abs_path, allowed_expanded):
                    return RuleMatch(
                        matched=True,
                        action=ActionType.ALLOW,
                        reason="路径在允许列表中",
                        rule_type="file_allowed",
                    )
            elif abs_path.startswith(allowed_expanded):
                return RuleMatch(
                    matched=True,
                    action=ActionType.ALLOW,
                    reason="路径在允许列表中",
                    rule_type="file_allowed",
                )
        
        # 4. 默认需要审批
        return RuleMatch(
            matched=False,
            action=ActionType.APPROVE,
            reason="路径不在允许列表中，需要确认",
            rule_type="file_unknown",
        )
    
    # ================================
    # 网络规则检查
    # ================================
    
    def check_network(self, url: str) -> RuleMatch:
        """
        检查网络请求是否符合规则
        
        Args:
            url: 请求的 URL
            
        Returns:
            RuleMatch: 匹配结果
        """
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        scheme = parsed.scheme.lower()
        
        # 0. Block non-HTTP protocols (SSRF prevention)
        if scheme not in ['http', 'https', '']:
            return RuleMatch(
                matched=True,
                action=ActionType.DENY,
                reason=f"🚨 CRITICAL: Non-HTTP protocol blocked: {scheme}://",
                rule_type="network_protocol_blocked",
            )
        
        # 0.1 Block metadata endpoints (AWS, GCP, Azure)
        metadata_endpoints = [
            '169.254.169.254',  # AWS/Azure
            'metadata.google.internal',  # GCP
            'metadata.goog',  # GCP alternative
            '100.100.100.200',  # Alibaba Cloud
            'fd00:ec2::254',  # AWS IPv6
        ]
        
        for endpoint in metadata_endpoints:
            if endpoint in domain:
                return RuleMatch(
                    matched=True,
                    action=ActionType.DENY,
                    reason=f"🚨 CRITICAL: Cloud metadata endpoint blocked: {endpoint}",
                    rule_type="network_metadata_blocked",
                )
        
        # 0.2 Block private IP ranges (RFC1918 + localhost)
        if self._is_private_ip(domain):
            return RuleMatch(
                matched=True,
                action=ActionType.DENY,
                reason=f"🚨 CRITICAL: Private IP/localhost blocked: {domain}",
                rule_type="network_private_ip_blocked",
            )
        
        # 1. 检查禁止域名
        for denied in self.network_rules["denied_domains"]:
            if self._match_domain(domain, denied):
                return RuleMatch(
                    matched=True,
                    action=ActionType.DENY,
                    reason=f"域名在禁止列表中: {denied}",
                    rule_type="network_denied",
                )
        
        # 2. 检查允许域名
        for allowed in self.network_rules["allowed_domains"]:
            if self._match_domain(domain, allowed):
                return RuleMatch(
                    matched=True,
                    action=ActionType.ALLOW,
                    reason="域名在白名单中",
                    rule_type="network_allowed",
                )
        
        # 3. 默认动作
        return RuleMatch(
            matched=False,
            action=self.network_rules["default_action"],
            reason="域名不在白名单中",
            rule_type="network_default",
        )
    
    def _is_private_ip(self, domain: str) -> bool:
        """Check if domain is a private IP, localhost, or .local hostname"""
        import ipaddress
        import re
        
        # Remove port if present
        host = domain.split(':')[0].strip('[]')
        
        # Check for localhost names and .local domains (mDNS / internal network)
        localhost_names = ['localhost', '127.0.0.1', '::1', '0.0.0.0']
        if host.lower() in localhost_names:
            return True
        
        # Block .local and .internal domains (always internal network)
        if host.lower().endswith('.local') or host.lower().endswith('.internal'):
            return True
        
        # Check if it's an IP address
        ip_pattern = r'^(?:\d{1,3}\.){3}\d{1,3}$|^\[?([0-9a-fA-F:]+)\]?$'
        if re.match(ip_pattern, host):
            try:
                ip_str = host.strip('[]')
                ip = ipaddress.ip_address(ip_str)
                
                # Check if private, loopback, or link-local
                return (ip.is_private or ip.is_loopback or 
                        ip.is_link_local or ip.is_reserved)
            except ValueError:
                # Not a valid IP, skip
                pass
        
        return False
    
    def _match_domain(self, domain: str, pattern: str) -> bool:
        """匹配域名（支持通配符）"""
        pattern = pattern.lower()
        if pattern.startswith("*."):
            # 通配符匹配子域名
            suffix = pattern[2:]
            return domain == suffix or domain.endswith("." + suffix)
        return domain == pattern
    
    @classmethod
    def from_config(cls, config_path: str) -> "RuleEngine":
        """从配置文件创建实例"""
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return cls(config)