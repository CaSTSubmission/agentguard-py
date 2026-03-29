"""
紧急暂停模块 (Panic Module)
一键拦截所有 Agent 操作，支持多种触发方式
"""

import asyncio
import time
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import json


class PanicState(Enum):
    """Panic 状态"""
    NORMAL = "normal"
    PANIC = "panic"


class PanicTrigger(Enum):
    """Panic 触发来源"""
    CLI = "cli"
    DASHBOARD = "dashboard"
    CLOUD = "cloud"
    API = "api"
    AUTO = "auto"


@dataclass
class PanicRecord:
    """Panic 记录"""
    timestamp: float = field(default_factory=time.time)
    state: str = PanicState.NORMAL.value
    trigger: str = ""
    reason: str = ""
    triggered_by: str = ""
    resolved_at: Optional[float] = None
    resolved_by: Optional[str] = None


class PanicManager:
    """
    紧急暂停管理器
    
    功能：
    - 一键 Panic：立即拦截所有 Agent 操作
    - Resume：确认安全后恢复
    - 支持本地 CLI、Dashboard、远程云端三种触发方式
    - 记录 Panic 历史
    """
    
    def __init__(self):
        """初始化 Panic 管理器"""
        self._state = PanicState.NORMAL
        self._current_panic: Optional[PanicRecord] = None
        self._history: list[PanicRecord] = []
        self._on_panic_callbacks: list[Callable] = []
        self._on_resume_callbacks: list[Callable] = []
        self._subscribers: list[asyncio.Queue] = []
    
    @property
    def is_panicking(self) -> bool:
        """当前是否处于 Panic 状态"""
        return self._state == PanicState.PANIC
    
    @property
    def state(self) -> PanicState:
        """获取当前状态"""
        return self._state
    
    def get_status(self) -> Dict[str, Any]:
        """获取 Panic 状态信息"""
        return {
            "state": self._state.value,
            "is_panicking": self.is_panicking,
            "current_panic": self._current_panic.__dict__ if self._current_panic else None,
            "panic_count": len([r for r in self._history if r.state == PanicState.PANIC.value]),
            "last_update": datetime.now().isoformat(),
        }
    
    async def panic(
        self,
        trigger: PanicTrigger = PanicTrigger.API,
        reason: str = "",
        triggered_by: str = "system",
    ) -> PanicRecord:
        """
        触发 Panic - 拦截所有后续操作
        
        Args:
            trigger: 触发来源
            reason: 触发原因
            triggered_by: 触发者
            
        Returns:
            Panic 记录
        """
        if self.is_panicking:
            return self._current_panic
        
        self._state = PanicState.PANIC
        
        record = PanicRecord(
            state=PanicState.PANIC.value,
            trigger=trigger.value,
            reason=reason,
            triggered_by=triggered_by,
        )
        
        self._current_panic = record
        self._history.append(record)
        
        # 触发回调
        for callback in self._on_panic_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(record)
                else:
                    callback(record)
            except Exception as e:
                print(f"Panic callback error: {e}")
        
        # 通知订阅者
        await self._broadcast({
            "event": "panic",
            "data": record.__dict__
        })
        
        return record
    
    async def resume(
        self,
        resolved_by: str = "system",
        reason: str = "",
    ) -> Optional[PanicRecord]:
        """
        恢复正常 - 解除 Panic 状态
        
        Args:
            resolved_by: 解除者
            reason: 解除原因
            
        Returns:
            更新后的 Panic 记录
        """
        if not self.is_panicking:
            return None
        
        self._state = PanicState.NORMAL
        
        if self._current_panic:
            self._current_panic.resolved_at = time.time()
            self._current_panic.resolved_by = resolved_by
            # 更新历史记录
            for record in self._history:
                if record.timestamp == self._current_panic.timestamp:
                    record.resolved_at = self._current_panic.resolved_at
                    record.resolved_by = resolved_by
                    break
        
        record = self._current_panic
        self._current_panic = None
        
        # 触发回调
        for callback in self._on_resume_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(record)
                else:
                    callback(record)
            except Exception as e:
                print(f"Resume callback error: {e}")
        
        # 通知订阅者
        await self._broadcast({
            "event": "resume",
            "data": {
                "resolved_by": resolved_by,
                "reason": reason,
                "resolved_at": time.time(),
            }
        })
        
        return record
    
    def check(self) -> bool:
        """
        检查是否允许操作
        
        Returns:
            True 表示允许操作，False 表示被拦截
        """
        return not self.is_panicking
    
    def block_if_panicking(self) -> None:
        """
        如果处于 Panic 状态，抛出异常
        
        Raises:
            RuntimeError: 如果处于 Panic 状态
        """
        if self.is_panicking:
            raise RuntimeError(
                f"🚨 AgentGuard 处于 Panic 状态，所有操作已被拦截。\n"
                f"原因: {self._current_panic.reason if self._current_panic else '未知'}\n"
                f"请使用 resume() 恢复正常操作。"
            )
    
    # ================================
    # 回调注册
    # ================================
    
    def on_panic(self, callback: Callable):
        """注册 Panic 触发回调"""
        self._on_panic_callbacks.append(callback)
    
    def on_resume(self, callback: Callable):
        """注册 Resume 回调"""
        self._on_resume_callbacks.append(callback)
    
    # ================================
    # SSE 支持
    # ================================
    
    async def subscribe(self) -> asyncio.Queue:
        """订阅 Panic 事件"""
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
            # 先发送当前状态
            yield {
                "event": "status",
                "data": json.dumps(self.get_status())
            }
            
            # 持续监听事件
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
                        "data": json.dumps(self.get_status())
                    }
        finally:
            await self.unsubscribe(queue)
    
    # ================================
    # 历史记录
    # ================================
    
    def get_history(self, limit: int = 50) -> list[PanicRecord]:
        """获取 Panic 历史"""
        return self._history[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        panic_count = len([r for r in self._history if r.state == PanicState.PANIC.value])
        
        total_duration = 0.0
        for record in self._history:
            if record.resolved_at and record.state == PanicState.PANIC.value:
                total_duration += record.resolved_at - record.timestamp
        
        return {
            "total_panics": panic_count,
            "total_duration_seconds": total_duration,
            "current_state": self._state.value,
            "history_count": len(self._history),
        }