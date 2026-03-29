"""
审批流模块 (Approval Queue Module)
处理需要审批的操作，支持 REST API 和 SSE 实时推送
"""

import asyncio
import time
import uuid
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json
from collections import OrderedDict
from sse_starlette.sse import EventSourceResponse


class ApprovalStatus(Enum):
    """审批状态"""
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    TIMEOUT = "timeout"


class ApprovalType(Enum):
    """审批类型"""
    COMMAND = "command"
    FILE_WRITE = "file_write"
    FILE_READ_SENSITIVE = "file_read_sensitive"
    NETWORK = "network"
    SKILL = "skill"


@dataclass
class ApprovalRequest:
    """审批请求"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: float = field(default_factory=time.time)
    approval_type: str = ""
    operation: str = ""
    reason: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    status: str = ApprovalStatus.PENDING.value
    resolved_at: Optional[float] = None
    resolved_by: Optional[str] = None
    resolution_reason: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "created_at_human": datetime.fromtimestamp(self.created_at).isoformat(),
            "approval_type": self.approval_type,
            "operation": self.operation,
            "reason": self.reason,
            "details": self.details,
            "status": self.status,
            "resolved_at": self.resolved_at,
            "resolved_by": self.resolved_by,
            "resolution_reason": self.resolution_reason,
        }


class ApprovalQueue:
    """
    审批队列
    
    功能：
    - 管理待审批的操作
    - 支持 approve / deny 操作
    - SSE 实时推送审批事件
    - 超时自动处理
    """
    
    def __init__(
        self,
        timeout_seconds: int = 60,
        max_queue_size: int = 100,
    ):
        """
        初始化审批队列
        
        Args:
            timeout_seconds: 审批超时时间（秒）
            max_queue_size: 最大队列大小
        """
        self.timeout_seconds = timeout_seconds
        self.max_queue_size = max_queue_size
        
        # 待审批队列（有序字典，按时间排序）
        self._pending: OrderedDict[str, ApprovalRequest] = OrderedDict()
        
        # 已处理的历史记录
        self._history: List[ApprovalRequest] = []
        
        # SSE 订阅者
        self._subscribers: List[asyncio.Queue] = []
        
        # 回调函数
        self._on_resolution: Optional[Callable] = None
    
    def set_on_resolution(self, callback: Callable):
        """设置审批结果回调"""
        self._on_resolution = callback
    
    async def add_request(
        self,
        approval_type: ApprovalType,
        operation: str,
        reason: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> ApprovalRequest:
        """
        添加审批请求
        
        Args:
            approval_type: 审批类型
            operation: 操作内容
            reason: 审批原因
            details: 额外详情
            
        Returns:
            创建的审批请求
        """
        request = ApprovalRequest(
            approval_type=approval_type.value,
            operation=operation,
            reason=reason,
            details=details or {},
        )
        
        self._pending[request.id] = request
        
        # 通知订阅者
        await self._broadcast({
            "event": "new_request",
            "data": request.to_dict()
        })
        
        return request
    
    def get_pending(self) -> List[ApprovalRequest]:
        """获取所有待审批请求"""
        return list(self._pending.values())
    
    def get_request(self, request_id: str) -> Optional[ApprovalRequest]:
        """获取指定审批请求"""
        return self._pending.get(request_id)
    
    async def approve(
        self,
        request_id: str,
        resolved_by: str = "system",
        reason: str = "",
    ) -> Optional[ApprovalRequest]:
        """
        批准审批请求
        
        Args:
            request_id: 请求 ID
            resolved_by: 批准者
            reason: 批准原因
            
        Returns:
            更新后的审批请求
        """
        request = self._pending.pop(request_id, None)
        if not request:
            return None
        
        request.status = ApprovalStatus.APPROVED.value
        request.resolved_at = time.time()
        request.resolved_by = resolved_by
        request.resolution_reason = reason
        
        # 添加到历史
        self._history.append(request)
        
        # 通知订阅者
        await self._broadcast({
            "event": "approved",
            "data": request.to_dict()
        })
        
        # 触发回调
        if self._on_resolution:
            await self._on_resolution(request)
        
        return request
    
    async def deny(
        self,
        request_id: str,
        resolved_by: str = "system",
        reason: str = "",
    ) -> Optional[ApprovalRequest]:
        """
        拒绝审批请求
        
        Args:
            request_id: 请求 ID
            resolved_by: 拒绝者
            reason: 拒绝原因
            
        Returns:
            更新后的审批请求
        """
        request = self._pending.pop(request_id, None)
        if not request:
            return None
        
        request.status = ApprovalStatus.DENIED.value
        request.resolved_at = time.time()
        request.resolved_by = resolved_by
        request.resolution_reason = reason
        
        # 添加到历史
        self._history.append(request)
        
        # 通知订阅者
        await self._broadcast({
            "event": "denied",
            "data": request.to_dict()
        })
        
        # 触发回调
        if self._on_resolution:
            await self._on_resolution(request)
        
        return request
    
    async def wait_for_resolution(
        self,
        request_id: str,
        timeout: Optional[int] = None,
    ) -> ApprovalRequest:
        """
        等待审批结果
        
        Args:
            request_id: 请求 ID
            timeout: 超时时间（秒）
            
        Returns:
            最终的审批请求状态
        """
        timeout = timeout or self.timeout_seconds
        start_time = time.time()
        
        while True:
            # 检查是否已处理
            for req in self._history:
                if req.id == request_id:
                    return req
            
            # 检查是否还在待处理
            if request_id not in self._pending:
                # 超时或被移除
                break
            
            # 检查超时
            if time.time() - start_time > timeout:
                request = self._pending.pop(request_id, None)
                if request:
                    request.status = ApprovalStatus.TIMEOUT.value
                    request.resolved_at = time.time()
                    request.resolution_reason = "审批超时"
                    self._history.append(request)
                return request
            
            await asyncio.sleep(0.5)
        
        # 返回历史中的记录
        for req in self._history:
            if req.id == request_id:
                return req
        
        raise RuntimeError(f"Request {request_id} not found")
    
    def get_history(self, limit: int = 50) -> List[ApprovalRequest]:
        """获取审批历史"""
        return self._history[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        pending_count = len(self._pending)
        
        approved_count = sum(
            1 for r in self._history if r.status == ApprovalStatus.APPROVED.value
        )
        denied_count = sum(
            1 for r in self._history if r.status == ApprovalStatus.DENIED.value
        )
        timeout_count = sum(
            1 for r in self._history if r.status == ApprovalStatus.TIMEOUT.value
        )
        
        return {
            "pending": pending_count,
            "approved": approved_count,
            "denied": denied_count,
            "timeout": timeout_count,
            "total_processed": len(self._history),
        }
    
    async def cleanup_expired(self) -> int:
        """清理超时的审批请求"""
        now = time.time()
        expired = []
        
        for request_id, request in self._pending.items():
            if now - request.created_at > self.timeout_seconds:
                expired.append(request_id)
        
        for request_id in expired:
            request = self._pending.pop(request_id)
            request.status = ApprovalStatus.TIMEOUT.value
            request.resolved_at = now
            request.resolution_reason = "审批超时"
            self._history.append(request)
            
            await self._broadcast({
                "event": "timeout",
                "data": request.to_dict()
            })
        
        return len(expired)
    
    # ================================
    # SSE 支持
    # ================================
    
    async def subscribe(self) -> asyncio.Queue:
        """订阅审批事件"""
        queue = asyncio.Queue()
        self._subscribers.append(queue)
        return queue
    
    async def unsubscribe(self, queue: asyncio.Queue):
        """取消订阅"""
        if queue in self._subscribers:
            self._subscribers.remove(queue)
    
    async def _broadcast(self, message: Dict[str, Any]):
        """广播消息给所有订阅者"""
        for queue in self._subscribers:
            try:
                await queue.put(message)
            except Exception:
                pass
    
    async def sse_stream(self):
        """生成 SSE 事件流"""
        queue = await self.subscribe()
        
        try:
            # 先发送当前待审批列表
            yield {
                "event": "initial",
                "data": json.dumps([r.to_dict() for r in self.get_pending()])
            }
            
            # 持续监听新事件
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield {
                        "event": message.get("event", "update"),
                        "data": json.dumps(message.get("data", {}))
                    }
                except asyncio.TimeoutError:
                    # 发送心跳
                    yield {
                        "event": "heartbeat",
                        "data": json.dumps({"timestamp": time.time()})
                    }
        finally:
            await self.unsubscribe(queue)