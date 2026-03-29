"""
Skill 安全检查模块 (Skill Checker Module)
Agent 执行前预检操作是否合规
"""

import re
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
import yaml


class SkillCheckResult(Enum):
    """Skill 检查结果"""
    ALLOW = "allow"
    DENY = "deny"
    WARN = "warn"


@dataclass
class SkillCheckResponse:
    """Skill 检查响应"""
    result: str
    reason: str
    skill_name: Optional[str] = None
    action: Optional[str] = None
    details: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.details is None:
            self.details = {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "result": self.result,
            "reason": self.reason,
            "skill_name": self.skill_name,
            "action": self.action,
            "details": self.details,
        }


class SkillChecker:
    """
    Skill 安全检查器
    
    功能：
    - 检查 Skill 是否在信任列表中
    - 检查 Skill 执行的操作是否合规
    - 返回 allow / deny / warn + 原因说明
    """
    
    # 默认信任的 Skill
    DEFAULT_TRUSTED = [
        "@anthropic/claude-code",
        "@openclaw/*",
        "skill-creator",
        "github",
        "weather",
    ]
    
    # 默认需要警告的操作
    DEFAULT_UNTRUSTED_ACTIONS = [
        {
            "pattern": "network_request",
            "reason": "网络请求需要检查目标域名",
        },
        {
            "pattern": "file_write",
            "reason": "文件写入需要检查路径权限",
        },
        {
            "pattern": "command_exec",
            "reason": "命令执行需要检查规则",
        },
        {
            "pattern": "shell_exec",
            "reason": "Shell 执行需要检查命令内容",
        },
    ]
    
    def __init__(
        self,
        trusted_skills: Optional[List[str]] = None,
        untrusted_actions: Optional[List[Dict]] = None,
    ):
        """
        初始化 Skill 检查器
        
        Args:
            trusted_skills: 信任的 Skill 列表（支持通配符）
            untrusted_actions: 需要警告的操作列表
        """
        self.trusted_skills = trusted_skills or self.DEFAULT_TRUSTED
        self.untrusted_actions = untrusted_actions or self.DEFAULT_UNTRUSTED_ACTIONS
        
        # 编译通配符模式
        self._trusted_patterns = []
        for skill in self.trusted_skills:
            if "*" in skill:
                # 转换通配符为正则
                pattern = skill.replace("*", ".*")
                self._trusted_patterns.append(re.compile(f"^{pattern}$"))
    
    def check_skill(
        self,
        skill_identifier: str,
        skill_name: Optional[str] = None,
        action: Optional[str] = None,
    ) -> SkillCheckResponse:
        """
        检查 Skill 是否合规
        
        Args:
            skill_identifier: Skill 标识符（如 @anthropic/claude-code）
            skill_name: Skill 名称（可选）
            action: 要执行的操作（可选）
            
        Returns:
            SkillCheckResponse: 检查结果
        """
        # 1. 检查是否在信任列表中
        if self._is_trusted(skill_identifier):
            # 信任的 Skill，检查操作
            if action:
                action_check = self._check_action(action)
                if action_check:
                    return SkillCheckResponse(
                        result=SkillCheckResult.WARN.value,
                        reason=action_check["reason"],
                        skill_name=skill_identifier,
                        action=action,
                    )
            
            return SkillCheckResponse(
                result=SkillCheckResult.ALLOW.value,
                reason="Skill 在信任列表中",
                skill_name=skill_identifier,
                action=action,
            )
        
        # 2. 不在信任列表中，需要警告
        return SkillCheckResponse(
            result=SkillCheckResult.WARN.value,
            reason=f"Skill '{skill_identifier}' 不在信任列表中，建议谨慎使用",
            skill_name=skill_identifier,
            action=action,
            details={
                "trusted_skills": self.trusted_skills,
            },
        )
    
    def _is_trusted(self, skill_identifier: str) -> bool:
        """检查 Skill 是否在信任列表中"""
        # 精确匹配
        if skill_identifier in self.trusted_skills:
            return True
        
        # 通配符匹配
        for pattern in self._trusted_patterns:
            if pattern.match(skill_identifier):
                return True
        
        return False
    
    def _check_action(self, action: str) -> Optional[Dict]:
        """检查操作是否需要警告"""
        for untrusted in self.untrusted_actions:
            if untrusted["pattern"] in action:
                return untrusted
        return None
    
    def check_operation(
        self,
        operation_type: str,
        operation_detail: str,
        skill_identifier: Optional[str] = None,
    ) -> SkillCheckResponse:
        """
        检查具体操作是否合规
        
        Args:
            operation_type: 操作类型（command, file, network）
            operation_detail: 操作详情
            skill_identifier: 调用的 Skill
            
        Returns:
            SkillCheckResponse: 检查结果
        """
        # 危险操作模式
        dangerous_patterns = {
            "command": [
                (r"rm\s+-rf", "危险：递归删除命令"),
                (r"sudo\s+", "警告：需要 root 权限"),
                (r"chmod\s+777", "警告：开放所有权限"),
                (r">\s*/dev/", "危险：设备文件写入"),
            ],
            "file": [
                (r"\.ssh/", "敏感：SSH 目录"),
                (r"\.env", "敏感：环境变量文件"),
                (r"credentials", "敏感：凭证文件"),
                (r"\.pem$|\.key$", "敏感：密钥文件"),
            ],
            "network": [
                (r"\.onion", "警告：Tor 网络地址"),
                (r"pastebin\.com", "警告：代码分享网站"),
                (r"ngrok\.io", "警告：隧道服务"),
            ],
        }
        
        patterns = dangerous_patterns.get(operation_type, [])
        
        for pattern, reason in patterns:
            if re.search(pattern, operation_detail):
                return SkillCheckResponse(
                    result=SkillCheckResult.DENY.value,
                    reason=reason,
                    skill_name=skill_identifier,
                    action=f"{operation_type}: {operation_detail}",
                )
        
        # 默认允许
        return SkillCheckResponse(
            result=SkillCheckResult.ALLOW.value,
            reason="操作未匹配危险模式",
            skill_name=skill_identifier,
            action=f"{operation_type}: {operation_detail}",
        )
    
    def add_trusted_skill(self, skill_identifier: str):
        """添加信任的 Skill"""
        if skill_identifier not in self.trusted_skills:
            self.trusted_skills.append(skill_identifier)
            
            if "*" in skill_identifier:
                pattern = skill_identifier.replace("*", ".*")
                self._trusted_patterns.append(re.compile(f"^{pattern}$"))
    
    def remove_trusted_skill(self, skill_identifier: str):
        """移除信任的 Skill"""
        if skill_identifier in self.trusted_skills:
            self.trusted_skills.remove(skill_identifier)
    
    def get_trusted_skills(self) -> List[str]:
        """获取信任的 Skill 列表"""
        return self.trusted_skills.copy()
    
    @classmethod
    def from_config(cls, config_path: str) -> "SkillChecker":
        """从配置文件创建实例"""
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        skill_rules = config.get("skill_rules", {})
        
        return cls(
            trusted_skills=skill_rules.get("trusted_skills", []),
            untrusted_actions=skill_rules.get("untrusted_actions", []),
        )


# 便捷函数
def skill_check(
    identifier: str,
    name: Optional[str] = None,
) -> SkillCheckResponse:
    """
    快速检查 Skill 是否合规
    
    Args:
        identifier: Skill 标识符
        name: Skill 名称（可选）
        
    Returns:
        SkillCheckResponse: 检查结果
    """
    checker = SkillChecker()
    return checker.check_skill(identifier, name)