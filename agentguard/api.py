"""
AgentGuard API Server
FastAPI service providing REST API and SSE endpoints
"""

import os
import asyncio
from typing import Optional, Dict, Any
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from .sanitizer import Sanitizer
from .rules import RuleEngine, ActionType
from .audit import AuditLogger, AuditAction, AuditResult
from .approval import ApprovalQueue, ApprovalType, ApprovalStatus
from .panic import PanicManager, PanicTrigger


# ================================
# Pydantic Models
# ================================

class CommandRequest(BaseModel):
    command: str
    session_id: Optional[str] = ""
    agent_id: Optional[str] = ""


class FileRequest(BaseModel):
    path: str
    operation: str  # "read" or "write"
    content: Optional[str] = ""
    session_id: Optional[str] = ""
    agent_id: Optional[str] = ""


class NetworkRequest(BaseModel):
    url: str
    method: Optional[str] = "GET"
    session_id: Optional[str] = ""
    agent_id: Optional[str] = ""


class SanitizeRequest(BaseModel):
    text: str
    skill_name: Optional[str] = None
    direction: Optional[str] = "output"  # "input" or "output"


class SkillCheckRequest(BaseModel):
    identifier: str
    name: Optional[str] = None
    action: Optional[str] = None


class ApprovalActionRequest(BaseModel):
    request_id: str
    resolved_by: str
    reason: Optional[str] = ""


class PanicRequest(BaseModel):
    reason: Optional[str] = ""
    trigger: Optional[str] = "api"
    triggered_by: Optional[str] = "api_user"


class ResumeRequest(BaseModel):
    resolved_by: str
    reason: Optional[str] = ""


# ================================
# AgentGuard API App
# ================================

def create_app(
    config_path: Optional[str] = None,
    rules_path: Optional[str] = None,
) -> FastAPI:
    """
    Create FastAPI application
    
    Args:
        config_path: Configuration file path
        rules_path: Rules file path
        
    Returns:
        FastAPI application instance
    """
    app = FastAPI(
        title="AgentGuard API",
        description="AI Agent Security Framework - Python Implementation",
        version="1.0.0",
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Load configuration
    config = {}
    if config_path and os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
    
    rules_config = {}
    if rules_path and os.path.exists(rules_path):
        with open(rules_path, 'r', encoding='utf-8') as f:
            rules_config = yaml.safe_load(f)
    
    # Initialize components
    app.state.sanitizer = Sanitizer(
        patterns=rules_config.get("sanitizer_rules", {}).get("patterns"),
        skill_whitelist=rules_config.get("sanitizer_rules", {}).get("skill_whitelist", []),
    )
    app.state.rules = RuleEngine(rules_config)
    app.state.audit = AuditLogger(
        db_path=config.get("audit", {}).get("db_path", "~/.agentguard-py/audit.db"),
    )
    app.state.approval = ApprovalQueue(
        timeout_seconds=config.get("policy", {}).get("approval_timeout", 60),
    )
    app.state.panic = PanicManager()
    
    # Dashboard directory
    dashboard_dir = Path(__file__).parent / "dashboard"
    
    # ================================
    # Routes: Dashboard
    # ================================
    
    @app.get("/", response_class=HTMLResponse)
    async def dashboard():
        """Serve dashboard HTML"""
        # Try enhanced version first
        enhanced_path = dashboard_dir / "index-enhanced.html"
        if enhanced_path.exists():
            return HTMLResponse(content=enhanced_path.read_text())
        
        # Fallback to original
        index_path = dashboard_dir / "index.html"
        if index_path.exists():
            return HTMLResponse(content=index_path.read_text())
        return HTMLResponse(content="<h1>Dashboard not found</h1>")
    
    @app.get("/static/css/style.css")
    async def dashboard_css():
        """Serve dashboard CSS"""
        css_path = dashboard_dir / "style.css"
        if css_path.exists():
            return FileResponse(css_path, media_type="text/css")
        return HTMLResponse(content="/* CSS not found */", status_code=404)
    
    @app.get("/static/js/app.js")
    async def dashboard_js():
        """Serve dashboard JavaScript (original)"""
        js_path = dashboard_dir / "app.js"
        if js_path.exists():
            return FileResponse(js_path, media_type="application/javascript")
        return HTMLResponse(content="// JS not found", status_code=404)
    
    @app.get("/static/js/app-enhanced.js")
    async def dashboard_js_enhanced():
        """Serve enhanced dashboard JavaScript"""
        js_path = dashboard_dir / "app-enhanced.js"
        if js_path.exists():
            return FileResponse(js_path, media_type="application/javascript")
        return HTMLResponse(content="// Enhanced JS not found", status_code=404)
    
    # ================================
    # Routes: Status
    # ================================
    
    @app.get("/api")
    async def api_root():
        """API root endpoint"""
        return {
            "name": "AgentGuard",
            "version": "1.0.0",
            "status": "running",
            "panic_state": app.state.panic.state.value,
        }
    
    @app.get("/status")
    async def status():
        """Get full status"""
        panic_status = app.state.panic.get_status()
        # Normalise state label: internal value is "panic", tests expect "panicking"
        if panic_status.get("state") == "panic":
            panic_status["state"] = "panicking"
        return {
            "panic": panic_status,
            "approval": app.state.approval.get_stats(),
            "audit": app.state.audit.get_stats(hours=24),
        }
    
    # ================================
    # Routes: Sanitizer
    # ================================
    
    @app.post("/sanitize")
    async def sanitize(request: SanitizeRequest):
        """Sanitize text"""
        if request.direction == "input":
            result = app.state.sanitizer.sanitize_input(request.text, request.skill_name)
        else:
            result = app.state.sanitizer.sanitize_output(request.text, request.skill_name)
        
        return {
            "original_length": len(request.text),
            "sanitized": result,
            "sanitized_text": result,  # alias for test compatibility
            "sanitized_length": len(result),
        }
    
    @app.post("/detect-secrets")
    async def detect_secrets(request: SanitizeRequest):
        """Detect sensitive information"""
        detected = app.state.sanitizer.detect_secrets(request.text)
        return {
            "count": len(detected),
            "secrets": detected,
        }
    
    # ================================
    # Routes: Rule Engine
    # ================================
    
    @app.post("/check/command")
    async def check_command(request: CommandRequest):
        """Check if command complies with rules"""
        # Panic check
        if app.state.panic.is_panicking:
            return JSONResponse(
                status_code=403,
                content={
                    "allowed": False,
                    "reason": "AgentGuard is in Panic mode",
                }
            )
        
        result = app.state.rules.check_command(request.command)
        
        # Log audit
        audit_result = AuditResult.ALLOWED if result.action == ActionType.ALLOW else AuditResult.DENIED
        app.state.audit.log_command(
            command=request.command,
            result=audit_result,
            reason=result.reason,
            session_id=request.session_id,
            agent_id=request.agent_id,
        )
        
        response = {
            "allowed": result.action == ActionType.ALLOW,
            "action": result.action.value,
            "reason": result.reason,
            "pattern": result.pattern,
        }
        
        # Needs approval
        if result.action == ActionType.APPROVE:
            approval_req = await app.state.approval.add_request(
                approval_type=ApprovalType.COMMAND,
                operation=request.command,
                reason=result.reason,
                details={"pattern": result.pattern},
            )
            response["approval_id"] = approval_req.id
            response["status"] = "pending_approval"
        
        return response
    
    @app.post("/check/file")
    async def check_file(request: FileRequest):
        """Check file path access permission"""
        if app.state.panic.is_panicking:
            return JSONResponse(
                status_code=403,
                content={
                    "allowed": False,
                    "reason": "AgentGuard is in Panic mode",
                }
            )
        
        result = app.state.rules.check_file_path(request.path, request.operation)
        
        # Log audit
        audit_result = AuditResult.ALLOWED if result.action == ActionType.ALLOW else AuditResult.DENIED
        app.state.audit.log_file_access(
            path=request.path,
            operation=request.operation,
            result=audit_result,
            reason=result.reason,
            session_id=request.session_id,
            agent_id=request.agent_id,
        )
        
        response = {
            "allowed": result.action == ActionType.ALLOW,
            "action": result.action.value,
            "reason": result.reason,
        }
        
        if result.action == ActionType.APPROVE:
            approval_req = await app.state.approval.add_request(
                approval_type=ApprovalType.FILE_WRITE if request.operation == "write" else ApprovalType.FILE_READ_SENSITIVE,
                operation=request.path,
                reason=result.reason,
            )
            response["approval_id"] = approval_req.id
        
        return response
    
    @app.post("/check/network")
    async def check_network(request: NetworkRequest):
        """Check if network request complies with rules"""
        if app.state.panic.is_panicking:
            return JSONResponse(
                status_code=403,
                content={
                    "allowed": False,
                    "reason": "AgentGuard is in Panic mode",
                }
            )
        
        result = app.state.rules.check_network(request.url)
        
        audit_result = AuditResult.ALLOWED if result.action == ActionType.ALLOW else AuditResult.DENIED
        app.state.audit.log_network(
            url=request.url,
            result=audit_result,
            reason=result.reason,
            session_id=request.session_id,
            agent_id=request.agent_id,
        )
        
        response = {
            "allowed": result.action == ActionType.ALLOW,
            "action": result.action.value,
            "reason": result.reason,
        }
        
        if result.action == ActionType.APPROVE:
            approval_req = await app.state.approval.add_request(
                approval_type=ApprovalType.NETWORK,
                operation=request.url,
                reason=result.reason,
            )
            response["approval_id"] = approval_req.id
        
        return response
    
    # ================================
    # Routes: Approval Queue
    # ================================
    
    @app.get("/approval/pending")
    async def get_pending_approvals():
        """Get pending approval list"""
        return {
            "count": len(app.state.approval.get_pending()),
            "requests": [r.to_dict() for r in app.state.approval.get_pending()],
        }
    
    @app.post("/approval/approve")
    async def approve_request(request: ApprovalActionRequest):
        """Approve request"""
        result = await app.state.approval.approve(
            request_id=request.request_id,
            resolved_by=request.resolved_by,
            reason=request.reason,
        )
        
        if not result:
            raise HTTPException(status_code=404, detail="Request not found")
        
        return {"status": "approved", "request": result.to_dict()}
    
    @app.post("/approval/deny")
    async def deny_request(request: ApprovalActionRequest):
        """Deny request"""
        result = await app.state.approval.deny(
            request_id=request.request_id,
            resolved_by=request.resolved_by,
            reason=request.reason,
        )
        
        if not result:
            raise HTTPException(status_code=404, detail="Request not found")
        
        return {"status": "denied", "request": result.to_dict()}
    
    @app.get("/approval/history")
    async def get_approval_history(limit: int = Query(50, ge=1, le=200)):
        """Get approval history"""
        return {
            "history": [r.to_dict() for r in app.state.approval.get_history(limit)],
        }
    
    @app.get("/approval/sse")
    async def approval_sse():
        """SSE realtime push for approval events"""
        return EventSourceResponse(app.state.approval.sse_stream())
    
    # ================================
    # Routes: Panic / Resume
    # ================================
    
    @app.get("/panic/status")
    async def get_panic_status():
        """Get Panic status"""
        return app.state.panic.get_status()
    
    @app.post("/panic")
    async def trigger_panic(request: PanicRequest):
        """Trigger Panic"""
        trigger = PanicTrigger(request.trigger)
        record = await app.state.panic.panic(
            trigger=trigger,
            reason=request.reason,
            triggered_by=request.triggered_by,
        )
        return {"status": "panicking", "state": "panicking", "record": record.__dict__}
    
    @app.post("/resume")
    async def trigger_resume(request: ResumeRequest):
        """Resume operation"""
        record = await app.state.panic.resume(
            resolved_by=request.resolved_by,
            reason=request.reason,
        )
        if not record:
            return {"status": "normal", "state": "normal", "message": "Not in panic state"}
        return {"status": "normal", "state": "normal", "record": record.__dict__}
    
    @app.get("/panic/sse")
    async def panic_sse():
        """SSE realtime push for Panic status"""
        return EventSourceResponse(app.state.panic.sse_stream())
    
    # ================================
    # Routes: Skill Check
    # ================================
    
    @app.post("/skill/check")
    async def check_skill(request: SkillCheckRequest):
        """Check if Skill is compliant"""
        from .skill_check import SkillChecker
        checker = SkillChecker()
        result = checker.check_skill(request.identifier, request.name, request.action)
        return result.to_dict()
    
    # ================================
    # Routes: Audit
    # ================================
    
    @app.get("/audit/stats")
    async def get_audit_stats(hours: int = Query(24, ge=1, le=168)):
        """Get audit statistics"""
        return app.state.audit.get_stats(hours)
    
    @app.get("/audit/logs")
    async def get_audit_logs(
        limit: int = Query(100, ge=1, le=500),
        offset: int = Query(0, ge=0),
        action: Optional[str] = None,
        result: Optional[str] = None,
    ):
        """Get audit logs"""
        logs = app.state.audit.query(
            action=action,
            result=result,
            limit=limit,
            offset=offset,
        )
        return {
            "count": len(logs),
            "logs": [l.to_dict() for l in logs],
        }
    
    @app.get("/audit/download")
    async def download_audit_logs(
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        action: Optional[str] = None,
        result: Optional[str] = None,
        session_id: Optional[str] = None,
    ):
        """
        Download audit logs as JSON file
        
        Query Parameters:
        - start_time: Unix timestamp (optional, filter logs after this time)
        - end_time: Unix timestamp (optional, filter logs before this time)
        - action: Filter by action type (optional)
        - result: Filter by result (optional)
        - session_id: Filter by session ID (optional)
        
        Returns:
        JSON file with filtered audit logs
        """
        from datetime import datetime
        from fastapi.responses import Response
        import json
        
        # Query all matching logs (no limit for download)
        logs = app.state.audit.query(
            action=action,
            result=result,
            session_id=session_id,
            start_time=start_time,
            end_time=end_time,
            limit=100000,  # High limit for export
            offset=0,
        )
        
        # Convert to dict format
        log_data = {
            "export_metadata": {
                "exported_at": datetime.now().isoformat(),
                "total_records": len(logs),
                "filters": {
                    "start_time": start_time,
                    "end_time": end_time,
                    "action": action,
                    "result": result,
                    "session_id": session_id,
                },
            },
            "logs": [l.to_dict() for l in logs],
        }
        
        # Generate filename with timestamp
        filename = f"agentguard_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        # Return as downloadable JSON
        json_content = json.dumps(log_data, ensure_ascii=False, indent=2)
        
        return Response(
            content=json_content,
            media_type="application/json",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
    
    # ================================
    # Routes: Dynamic Rule Management
    # ================================
    
    @app.post("/rules/network/allow")
    async def add_allowed_domain(domain: str):
        """Add domain to network whitelist"""
        if domain not in app.state.rules.network_rules["allowed_domains"]:
            app.state.rules.network_rules["allowed_domains"].append(domain)
            return {"status": "added", "domain": domain}
        return {"status": "already_exists", "domain": domain}
    
    @app.post("/rules/network/deny")
    async def add_denied_domain(domain: str):
        """Add domain to network blacklist"""
        if domain not in app.state.rules.network_rules["denied_domains"]:
            app.state.rules.network_rules["denied_domains"].append(domain)
            return {"status": "added", "domain": domain}
        return {"status": "already_exists", "domain": domain}
    
    @app.post("/rules/file/allow")
    async def add_allowed_path(path: str):
        """Add path to file whitelist"""
        expanded = os.path.expanduser(path)
        if expanded not in app.state.rules.file_rules["allowed_paths"]:
            app.state.rules.file_rules["allowed_paths"].append(expanded)
            return {"status": "added", "path": expanded}
        return {"status": "already_exists", "path": expanded}
    
    @app.post("/rules/file/deny")
    async def add_denied_path(path: str):
        """Add path to file blacklist"""
        expanded = os.path.expanduser(path)
        if expanded not in app.state.rules.file_rules["denied_paths"]:
            app.state.rules.file_rules["denied_paths"].append(expanded)
            return {"status": "added", "path": expanded}
        return {"status": "already_exists", "path": expanded}
    
    @app.delete("/rules/network/allow/{domain}")
    async def remove_allowed_domain(domain: str):
        """Remove domain from network whitelist"""
        if domain in app.state.rules.network_rules["allowed_domains"]:
            app.state.rules.network_rules["allowed_domains"].remove(domain)
            return {"status": "removed", "domain": domain}
        return {"status": "not_found", "domain": domain}
    
    @app.delete("/rules/file/allow")
    async def remove_allowed_path(path: str):
        """Remove path from file whitelist"""
        expanded = os.path.expanduser(path)
        if expanded in app.state.rules.file_rules["allowed_paths"]:
            app.state.rules.file_rules["allowed_paths"].remove(expanded)
            return {"status": "removed", "path": expanded}
        return {"status": "not_found", "path": expanded}
    
    @app.get("/rules/list")
    async def list_rules():
        """Get current runtime rules"""
        return {
            "network": {
                "allowed_domains": app.state.rules.network_rules["allowed_domains"],
                "denied_domains": app.state.rules.network_rules["denied_domains"],
            },
            "file": {
                "allowed_paths": app.state.rules.file_rules["allowed_paths"],
                "denied_paths": app.state.rules.file_rules["denied_paths"],
            },
        }
    
    return app


# Default application
app = create_app(
    config_path=os.path.expanduser("~/.agentguard-py/config.yaml"),
    rules_path=os.path.expanduser("~/.agentguard-py/rules.yaml"),
)