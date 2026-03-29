"""
敏感信息脱敏模块 (Sanitizer Module)
自动识别并过滤 15 类敏感信息，支持输入+输出双向脱敏
"""

import re
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
import yaml


@dataclass
class SanitizerPattern:
    """脱敏模式定义"""
    name: str
    pattern: str
    replacement: str
    compiled: re.Pattern = None
    
    def __post_init__(self):
        self.compiled = re.compile(self.pattern)


class Sanitizer:
    """
    敏感信息脱敏引擎
    
    支持 15 类敏感信息识别：
    - AWS Access Key / Secret Key
    - GitHub Token / GitLab Token
    - JWT Token / Bearer Token
    - SSH 私钥
    - 数据库连接串
    - API Key (通用模式)
    - Slack / Stripe / SendGrid Token
    - Private Key (通用)
    - Password / Secret (配置文件中)
    """
    
    # 内置的默认模式
    DEFAULT_PATTERNS = [
        # AWS Access Key
        {
            "name": "aws_access_key",
            "pattern": r"(A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}",
            "replacement": "[AWS_ACCESS_KEY_REDACTED]"
        },
        # AWS Secret Key
        {
            "name": "aws_secret_key", 
            "pattern": r"(?i)aws(.{0,20})?['\"][0-9a-zA-Z/+=]{40}['\"]",
            "replacement": "[AWS_SECRET_KEY_REDACTED]"
        },
        # GitHub Token
        {
            "name": "github_token",
            "pattern": r"ghp_[A-Za-z0-9]{36}|gho_[A-Za-z0-9]{36}|ghu_[A-Za-z0-9]{36}|ghs_[A-Za-z0-9]{36}|ghr_[A-Za-z0-9]{36}",
            "replacement": "[GITHUB_TOKEN_REDACTED]"
        },
        # GitLab Token
        {
            "name": "gitlab_token",
            "pattern": r"glpat-[A-Za-z0-9\-_]{20}",
            "replacement": "[GITLAB_TOKEN_REDACTED]"
        },
        # JWT Token
        {
            "name": "jwt_token",
            "pattern": r"eyJ[A-Za-z0-9-_=]+\.eyJ[A-Za-z0-9-_=]+\.[A-Za-z0-9-_.+/=]*",
            "replacement": "[JWT_TOKEN_REDACTED]"
        },
        # Bearer Token
        {
            "name": "bearer_token",
            "pattern": r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*",
            "replacement": "[BEARER_TOKEN_REDACTED]"
        },
        # SSH Private Key
        {
            "name": "ssh_private_key",
            "pattern": r"-----BEGIN (?:RSA |DSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |DSA |EC |OPENSSH )?PRIVATE KEY-----",
            "replacement": "[SSH_PRIVATE_KEY_REDACTED]"
        },
        # Database Connection String
        {
            "name": "db_connection_string",
            "pattern": r"(?i)(mysql|postgres|mongodb|redis|postgresql)://[^\s'\"]+:[^\s'\"]+@[^\s'\"]+",
            "replacement": "[DB_CONNECTION_REDACTED]"
        },
        # Generic API Key
        {
            "name": "api_key",
            "pattern": r"(?i)(api[_-]?key|apikey)\s*[=:]\s*['\"][A-Za-z0-9\-_]{20,}['\"]",
            "replacement": "[API_KEY_REDACTED]"
        },
        # Slack Token
        {
            "name": "slack_token",
            "pattern": r"xox[baprs]-[0-9]{10,13}-[0-9]{10,13}-[A-Za-z0-9]{24}",
            "replacement": "[SLACK_TOKEN_REDACTED]"
        },
        # Stripe Key
        {
            "name": "stripe_key",
            "pattern": r"(?i)sk_live_[0-9a-zA-Z]{24}|rk_live_[0-9a-zA-Z]{24}",
            "replacement": "[STRIPE_KEY_REDACTED]"
        },
        # SendGrid Token
        {
            "name": "sendgrid_token",
            "pattern": r"SG\.[A-Za-z0-9\-_]{22}\.[A-Za-z0-9\-_]{43}",
            "replacement": "[SENDGRID_TOKEN_REDACTED]"
        },
        # Private Key (Generic)
        {
            "name": "private_key",
            "pattern": r"-----BEGIN PRIVATE KEY-----[\s\S]*?-----END PRIVATE KEY-----",
            "replacement": "[PRIVATE_KEY_REDACTED]"
        },
        # Password
        {
            "name": "password",
            "pattern": r"(?i)(password|passwd|pwd)\s*[=:]\s*['\"][^'\"]{8,}['\"]",
            "replacement": "[PASSWORD_REDACTED]"
        },
        # Secret/Token generic
        {
            "name": "secret_token",
            "pattern": r"(?i)(secret|token)\s*[=:]\s*['\"][A-Za-z0-9\-_]{16,}['\"]",
            "replacement": "[SECRET_REDACTED]"
        },
    ]
    
    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        patterns: Optional[List[Dict]] = None,
        skill_whitelist: Optional[List[str]] = None,
        enabled: bool = True,
        input_sanitization: bool = True,
        output_sanitization: bool = True,
    ):
        """
        初始化脱敏引擎
        
        Args:
            config: 配置字典（从 rules.yaml 加载）
            patterns: 自定义模式列表
            skill_whitelist: Skill 白名单（豁免脱敏）
            enabled: 是否启用脱敏
            input_sanitization: 是否对输入脱敏
            output_sanitization: 是否对输出脱敏
        """
        self.enabled = enabled
        self.input_sanitization = input_sanitization
        self.output_sanitization = output_sanitization
        self.skill_whitelist = set(skill_whitelist or [])
        self.patterns: List[SanitizerPattern] = []
        
        # 加载模式
        if patterns:
            self._load_patterns(patterns)
        else:
            self._load_patterns(self.DEFAULT_PATTERNS)
    
    def _load_patterns(self, patterns):
        """加载脱敏模式
        
        Supports two formats:
        1. List format: [{"name": "...", "pattern": "...", "replacement": "..."}]
        2. Dict format: {"name": {"pattern": "...", "replacement": "..."}}  (from YAML config)
        """
        # Convert dict format to list format
        if isinstance(patterns, dict):
            patterns = [
                {"name": k, "pattern": v["pattern"], "replacement": v["replacement"]}
                for k, v in patterns.items()
                if isinstance(v, dict) and "pattern" in v and "replacement" in v
            ]
        
        for p in patterns:
            try:
                sp = SanitizerPattern(
                    name=p["name"],
                    pattern=p["pattern"],
                    replacement=p["replacement"],
                )
                self.patterns.append(sp)
            except Exception as e:
                print(f"Warning: Failed to load pattern {p.get('name', 'unknown')}: {e}")
    
    def sanitize(self, text: str, skill_name: Optional[str] = None) -> str:
        """
        对文本进行脱敏处理
        
        Args:
            text: 需要脱敏的文本
            skill_name: 当前 Skill 名称（用于白名单检查）
            
        Returns:
            脱敏后的文本
        """
        if not self.enabled:
            return text
        
        # 检查 Skill 白名单
        if skill_name and skill_name in self.skill_whitelist:
            return text
        
        result = text
        for pattern in self.patterns:
            try:
                result = pattern.compiled.sub(pattern.replacement, result)
            except Exception as e:
                print(f"Warning: Pattern {pattern.name} failed: {e}")
        
        return result
    
    def sanitize_input(self, text: str, skill_name: Optional[str] = None) -> str:
        """对输入进行脱敏"""
        if not self.input_sanitization:
            return text
        return self.sanitize(text, skill_name)
    
    def sanitize_output(self, text: str, skill_name: Optional[str] = None) -> str:
        """对输出进行脱敏"""
        if not self.output_sanitization:
            return text
        return self.sanitize(text, skill_name)
    
    def detect_secrets(self, text: str) -> List[Dict[str, Any]]:
        """
        检测文本中的敏感信息（不脱敏，仅返回检测结果）
        
        Args:
            text: 需要检测的文本
            
        Returns:
            检测到的敏感信息列表
        """
        detected = []
        
        for pattern in self.patterns:
            matches = pattern.compiled.finditer(text)
            for match in matches:
                detected.append({
                    "type": pattern.name,
                    "value": match.group()[:20] + "..." if len(match.group()) > 20 else match.group(),
                    "start": match.start(),
                    "end": match.end(),
                })
        
        return detected
    
    def add_pattern(self, name: str, pattern: str, replacement: str):
        """动态添加脱敏模式"""
        sp = SanitizerPattern(name=name, pattern=pattern, replacement=replacement)
        self.patterns.append(sp)
    
    def add_to_whitelist(self, skill_name: str):
        """添加 Skill 到白名单"""
        self.skill_whitelist.add(skill_name)
    
    def remove_from_whitelist(self, skill_name: str):
        """从白名单移除 Skill"""
        self.skill_whitelist.discard(skill_name)
    
    @classmethod
    def from_config(cls, config_path: str) -> "Sanitizer":
        """从配置文件创建实例"""
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        sanitizer_config = config.get('sanitizer_rules', {})
        
        return cls(
            enabled=sanitizer_config.get('enabled', True),
            patterns=sanitizer_config.get('patterns'),
            skill_whitelist=sanitizer_config.get('skill_whitelist', []),
        )