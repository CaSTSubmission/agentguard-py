"""
审计日志模块 (Audit Logger Module)
使用 SQLite 记录所有操作，支持查询和统计
"""

import os
import json
import time
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum
import sqlite3
from contextlib import contextmanager


class AuditAction(Enum):
    """审计操作类型"""
    COMMAND_EXEC = "command_exec"
    FILE_READ = "file_read"
    FILE_WRITE = "file_write"
    NETWORK_REQUEST = "network_request"
    SKILL_CHECK = "skill_check"
    PANIC_TRIGGER = "panic_trigger"
    APPROVAL_APPROVE = "approval_approve"
    APPROVAL_DENY = "approval_deny"
    RULE_DENY = "rule_deny"


class AuditResult(Enum):
    """审计结果"""
    ALLOWED = "allowed"
    DENIED = "denied"
    APPROVED = "approved"
    PENDING = "pending"
    ERROR = "error"


@dataclass
class AuditEntry:
    """审计日志条目"""
    id: Optional[int] = None
    timestamp: float = 0.0
    action: str = ""
    result: str = ""
    operation: str = ""
    reason: str = ""
    details: str = "{}"  # JSON 格式的额外详情
    session_id: str = ""
    agent_id: str = ""
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AuditLogger:
    """
    审计日志记录器
    
    功能：
    - 记录所有 AI Agent 操作
    - 支持查询和统计
    - 自动清理过期日志
    """
    
    # 创建表的 SQL
    CREATE_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp REAL NOT NULL,
        action TEXT NOT NULL,
        result TEXT NOT NULL,
        operation TEXT NOT NULL,
        reason TEXT,
        details TEXT,
        session_id TEXT,
        agent_id TEXT
    );
    
    CREATE INDEX IF NOT EXISTS idx_timestamp ON audit_log(timestamp);
    CREATE INDEX IF NOT EXISTS idx_action ON audit_log(action);
    CREATE INDEX IF NOT EXISTS idx_result ON audit_log(result);
    """
    
    def __init__(
        self,
        db_path: str = "~/.agentguard-py/audit.db",
        max_size_mb: int = 500,
        retention_days: int = 90,
    ):
        """
        初始化审计日志
        
        Args:
            db_path: 数据库路径
            max_size_mb: 最大大小（MB）
            retention_days: 日志保留天数
        """
        self.db_path = os.path.expanduser(db_path)
        self.max_size_mb = max_size_mb
        self.retention_days = retention_days
        
        # 确保目录存在
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        # 初始化数据库
        self._init_db()
    
    @contextmanager
    def _get_connection(self):
        """获取数据库连接的上下文管理器"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def _init_db(self):
        """初始化数据库表"""
        with self._get_connection() as conn:
            conn.executescript(self.CREATE_TABLE_SQL)
            conn.commit()
    
    def log(
        self,
        action: AuditAction,
        result: AuditResult,
        operation: str,
        reason: str = "",
        details: Optional[Dict[str, Any]] = None,
        session_id: str = "",
        agent_id: str = "",
    ) -> int:
        """
        记录审计日志
        
        Args:
            action: 操作类型
            result: 操作结果
            operation: 操作内容
            reason: 原因说明
            details: 额外详情
            session_id: 会话 ID
            agent_id: Agent ID
            
        Returns:
            插入的记录 ID
        """
        entry = AuditEntry(
            timestamp=time.time(),
            action=action.value,
            result=result.value,
            operation=operation,
            reason=reason,
            details=json.dumps(details or {}, ensure_ascii=False),
            session_id=session_id,
            agent_id=agent_id,
        )
        
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO audit_log 
                (timestamp, action, result, operation, reason, details, session_id, agent_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.timestamp,
                    entry.action,
                    entry.result,
                    entry.operation,
                    entry.reason,
                    entry.details,
                    entry.session_id,
                    entry.agent_id,
                )
            )
            conn.commit()
            return cursor.lastrowid
    
    def log_command(
        self,
        command: str,
        result: AuditResult,
        reason: str = "",
        session_id: str = "",
        agent_id: str = "",
    ) -> int:
        """记录命令执行日志"""
        return self.log(
            action=AuditAction.COMMAND_EXEC,
            result=result,
            operation=command,
            reason=reason,
            session_id=session_id,
            agent_id=agent_id,
        )
    
    def log_file_access(
        self,
        path: str,
        operation: str,  # "read" or "write"
        result: AuditResult,
        reason: str = "",
        session_id: str = "",
        agent_id: str = "",
    ) -> int:
        """记录文件访问日志"""
        action = AuditAction.FILE_READ if operation == "read" else AuditAction.FILE_WRITE
        return self.log(
            action=action,
            result=result,
            operation=path,
            reason=reason,
            session_id=session_id,
            agent_id=agent_id,
        )
    
    def log_network(
        self,
        url: str,
        result: AuditResult,
        reason: str = "",
        session_id: str = "",
        agent_id: str = "",
    ) -> int:
        """记录网络请求日志"""
        return self.log(
            action=AuditAction.NETWORK_REQUEST,
            result=result,
            operation=url,
            reason=reason,
            session_id=session_id,
            agent_id=agent_id,
        )
    
    def query(
        self,
        action: Optional[str] = None,
        result: Optional[str] = None,
        session_id: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditEntry]:
        """
        查询审计日志
        
        Args:
            action: 过滤操作类型
            result: 过滤结果
            session_id: 过滤会话 ID
            start_time: 开始时间戳
            end_time: 结束时间戳
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            匹配的日志条目列表
        """
        conditions = []
        params = []
        
        if action:
            conditions.append("action = ?")
            params.append(action)
        if result:
            conditions.append("result = ?")
            params.append(result)
        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if start_time:
            conditions.append("timestamp >= ?")
            params.append(start_time)
        if end_time:
            conditions.append("timestamp <= ?")
            params.append(end_time)
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        
        sql = f"""
            SELECT * FROM audit_log 
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])
        
        with self._get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_entry(row) for row in rows]
    
    def _row_to_entry(self, row: sqlite3.Row) -> AuditEntry:
        """将数据库行转换为 AuditEntry"""
        return AuditEntry(
            id=row["id"],
            timestamp=row["timestamp"],
            action=row["action"],
            result=row["result"],
            operation=row["operation"],
            reason=row["reason"],
            details=row["details"],
            session_id=row["session_id"],
            agent_id=row["agent_id"],
        )
    
    def get_stats(self, hours: int = 24) -> Dict[str, Any]:
        """
        获取统计信息
        
        Args:
            hours: 统计最近多少小时的数据
            
        Returns:
            统计信息字典
        """
        start_time = time.time() - (hours * 3600)
        
        with self._get_connection() as conn:
            # 总操作数
            total = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE timestamp >= ?",
                (start_time,)
            ).fetchone()[0]
            
            # 按结果统计
            by_result = conn.execute(
                """
                SELECT result, COUNT(*) as count 
                FROM audit_log 
                WHERE timestamp >= ?
                GROUP BY result
                """,
                (start_time,)
            ).fetchall()
            
            # 按操作类型统计
            by_action = conn.execute(
                """
                SELECT action, COUNT(*) as count 
                FROM audit_log 
                WHERE timestamp >= ?
                GROUP BY action
                """,
                (start_time,)
            ).fetchall()
            
            # 拦截数
            denied = conn.execute(
                """
                SELECT COUNT(*) FROM audit_log 
                WHERE timestamp >= ? AND result = 'denied'
                """,
                (start_time,)
            ).fetchone()[0]
            
            return {
                "total_operations": total,
                "denied_count": denied,
                "by_result": {row["result"]: row["count"] for row in by_result},
                "by_action": {row["action"]: row["count"] for row in by_action},
                "hours": hours,
            }
    
    def cleanup(self):
        """清理过期日志"""
        cutoff_time = time.time() - (self.retention_days * 86400)
        
        with self._get_connection() as conn:
            deleted = conn.execute(
                "DELETE FROM audit_log WHERE timestamp < ?",
                (cutoff_time,)
            ).rowcount
            conn.commit()
        
        return deleted
    
    def get_size_mb(self) -> float:
        """获取数据库大小（MB）"""
        if os.path.exists(self.db_path):
            return os.path.getsize(self.db_path) / (1024 * 1024)
        return 0.0