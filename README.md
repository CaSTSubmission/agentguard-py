# AgentGuard - Python Implementation

🛡️ **AI Agent Security Framework** - 保护 AI Agent 操作的安全框架

## 功能特性

### 一、敏感信息脱敏 (Sanitizer)

自动识别并过滤 **15 类敏感信息**，支持输入+输出双向脱敏：

- AWS Access Key / Secret Key
- GitHub Token / GitLab Token
- JWT Token / Bearer Token
- SSH 私钥
- 数据库连接串
- API Key (通用模式)
- Slack / Stripe / SendGrid Token
- Password / Secret (配置文件中)
- Private Key (通用)

```python
from agentguard import Sanitizer

sanitizer = Sanitizer()

# 脱敏文本
text = "My API key is sk_live_1234567890abcdefghijkl"
result = sanitizer.sanitize(text)
# Output: "My API key is [STRIPE_KEY_REDACTED]"

# 检测敏感信息
detected = sanitizer.detect_secrets(text)
# Returns list of detected secrets with types and positions
```

### 二、审批流 (Approval Queue)

命中 `supervised` 规则时，操作进入审批队列：

- REST API 支持 `approve` / `deny`
- SSE 实时推送审批事件
- 超时自动处理

```python
from agentguard import ApprovalQueue, ApprovalType

queue = ApprovalQueue(timeout_seconds=60)

# 添加审批请求
request = await queue.add_request(
    approval_type=ApprovalType.COMMAND,
    operation="rm -rf /tmp/test",
    reason="删除操作需要确认"
)

# 等待审批结果
result = await queue.wait_for_resolution(request.id)

# 审批操作
await queue.approve(request.id, resolved_by="admin")
# 或
await queue.deny(request.id, resolved_by="admin", reason="不安全")
```

### 三、紧急暂停 (Panic / Resume)

一键拦截所有 Agent 操作：

```python
from agentguard import PanicManager, PanicTrigger

panic = PanicManager()

# 触发 Panic
await panic.panic(
    trigger=PanicTrigger.CLI,
    reason="检测到异常行为",
    triggered_by="admin"
)

# 检查状态
if not panic.check():
    raise RuntimeError("操作被拦截")

# 恢复运行
await panic.resume(resolved_by="admin", reason="问题已修复")
```

### 四、Skill 安全检查

Agent 执行前预检操作是否合规：

```python
from agentguard import SkillChecker

checker = SkillChecker()

# 检查 Skill 是否可信
result = checker.check_skill("@anthropic/claude-code")
# result.result = "allow"

result = checker.check_skill("unknown-skill")
# result.result = "warn"
# result.reason = "Skill 'unknown-skill' 不在信任列表中"
```

---

## 安装

```bash
# 克隆项目
git clone https://github.com/example/agentguard-py.git
cd agentguard-py

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -e .
```

---

## 快速开始

### 启动 Daemon

```bash
# 启动服务
agentguard daemon start

# 查看状态
agentguard status

# 停止服务
agentguard daemon stop
```

### 使用 API

```bash
# 检查命令
curl -X POST http://localhost:19820/check/command \
  -H "Content-Type: application/json" \
  -d '{"command": "rm -rf /tmp/test"}'

# 脱敏文本
curl -X POST http://localhost:19820/sanitize \
  -H "Content-Type: application/json" \
  -d '{"text": "My password is secret123"}'

# 触发 Panic
curl -X POST http://localhost:19820/panic \
  -H "Content-Type: application/json" \
  -d '{"reason": "检测到异常"}'

# 恢复运行
curl -X POST http://localhost:19820/resume \
  -H "Content-Type: application/json" \
  -d '{"resolved_by": "admin"}'
```

### SSE 实时推送

```javascript
// 订阅审批事件
const eventSource = new EventSource('http://localhost:19820/approval/sse');
eventSource.onmessage = (event) => {
  console.log('Approval event:', JSON.parse(event.data));
};

// 订阅 Panic 状态
const panicSource = new EventSource('http://localhost:19820/panic/sse');
panicSource.onmessage = (event) => {
  console.log('Panic status:', JSON.parse(event.data));
};
```

---

## 配置

### config.yaml

```yaml
daemon:
  api_port: 19820
  web_port: 19821

policy:
  mode: permissive  # strict, permissive, supervised
  approval_timeout: 60

audit:
  db_path: ~/.agentguard-py/audit.db
  retention_days: 90
```

### rules.yaml

```yaml
command_rules:
  blacklist:
    - pattern: "rm\\s+-rf\\s+/"
      action: deny
      reason: "危险：递归删除系统目录"
  
  supervised:
    - pattern: "sudo\\s+"
      action: approve
      reason: "特权命令需要确认"

file_rules:
  denied_paths:
    - ~/.ssh
    - ~/.gnupg

network_rules:
  allowed_domains:
    - api.github.com
    - pypi.org
```

---

## API 端点

| 端点 | 方法 | 描述 |
|-----|------|------|
| `/` | GET | API 状态 |
| `/status` | GET | 完整状态信息 |
| `/sanitize` | POST | 文本脱敏 |
| `/detect-secrets` | POST | 检测敏感信息 |
| `/check/command` | POST | 检查命令 |
| `/check/file` | POST | 检查文件路径 |
| `/check/network` | POST | 检查网络请求 |
| `/approval/pending` | GET | 待审批列表 |
| `/approval/approve` | POST | 批准请求 |
| `/approval/deny` | POST | 拒绝请求 |
| `/approval/sse` | GET | SSE 审批事件流 |
| `/panic` | POST | 触发 Panic |
| `/resume` | POST | 恢复运行 |
| `/panic/sse` | GET | SSE Panic 状态流 |
| `/skill/check` | POST | Skill 安全检查 |
| `/audit/stats` | GET | 审计统计 |
| `/audit/logs` | GET | 审计日志 |

---

## 项目结构

```
agentguard-py/
├── agentguard/
│   ├── __init__.py      # 包入口
│   ├── sanitizer.py     # 敏感信息脱敏
│   ├── rules.py         # 规则引擎
│   ├── audit.py         # 审计日志
│   ├── approval.py      # 审批队列
│   ├── panic.py         # 紧急暂停
│   ├── skill_check.py   # Skill 安全检查
│   ├── api.py           # FastAPI 服务
│   └── cli.py           # CLI 工具
├── config/
│   ├── config.yaml      # 主配置
│   └── rules.yaml       # 规则配置
├── tests/
│   └── test_*.py        # 测试文件
├── main.py              # 入口文件
├── pyproject.toml       # 项目配置
└── README.md            # 本文件
```

---

## 开发

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试
pytest

# 代码格式化
black agentguard/

# 代码检查
ruff check agentguard/
```

---

## License

MIT License