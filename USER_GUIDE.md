# AgentGuard User Guide

**Welcome to the enhanced AgentGuard!** This guide shows you how to use the new features.

---

## 🌐 Web Dashboard

### Accessing the Dashboard

```bash
# Open in your browser
http://localhost:19820
```

### Dashboard Features

#### 📊 Dashboard Tab
- **Real-time Statistics** - See operations blocked/allowed in last 24h
- **Emergency Panic Button** - Instantly block all agent operations
- **Approval Queue** - Approve/deny operations awaiting review
- **Audit Log** - See recent security events

#### 🛠️ Rule Management Tab
Add or remove security rules **without restarting the server**!

**Allowed Websites:**
- Type domain (e.g., `api.github.com`)
- Click "Add"
- Rule applies immediately

**Blocked Websites:**
- Type domain to block (e.g., `malicious.com`)
- Click "Add"
- Traffic to this domain will be denied

**Safe File Paths:**
- Type path (e.g., `~/projects/**`)
- Click "Add"
- Files in this path can be accessed

**Blocked File Paths:**
- Type path to block (e.g., `~/.ssh/**`)
- Click "Add"
- Access to these files will be denied

**Removing Rules:**
- Click the "Remove" button next to any rule
- Removal is instant

#### 🧪 Testing Tab

**Secret Detection:**
1. Paste text with potential secrets (API keys, passwords, tokens)
2. Click "🔍 Detect Secrets" to scan
3. Click "🧹 Sanitize" to redact them

**Command Checker:**
- Enter a command (e.g., `rm -rf /`)
- Click "Check"
- See if it would be ✅ ALLOWED, ⏸️ REQUIRES APPROVAL, or 🛑 BLOCKED

**File Path Checker:**
- Enter a file path (e.g., `/etc/shadow`)
- Click "Check"
- See if access would be allowed

**URL Checker:**
- Enter a URL (e.g., `http://169.254.169.254`)
- Click "Check"
- See if the request would be allowed

---

## 🔧 API Usage

### Check Command Safety

```bash
curl -X POST http://localhost:19820/check/command \
  -H "Content-Type: application/json" \
  -d '{"command": "ls -la"}'

# Response:
{
  "allowed": true,
  "action": "allow",
  "reason": "命令在白名单中"
}
```

### Detect Secrets

```bash
curl -X POST http://localhost:19820/detect-secrets \
  -H "Content-Type: application/json" \
  -d '{"text": "AWS_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE"}'

# Response:
{
  "count": 1,
  "secrets": [
    {
      "type": "aws_access_key",
      "value": "AKIAIOSFODNN7EXAMPLE",
      "start": 15,
      "end": 35
    }
  ]
}
```

### Sanitize Text

```bash
curl -X POST http://localhost:19820/sanitize \
  -H "Content-Type: application/json" \
  -d '{"text": "My token is ghp_1234567890abcdefghijklmnopqrst"}'

# Response:
{
  "sanitized": "My token is [GITHUB_TOKEN_REDACTED]"
}
```

### Add Network Rule (Live!)

```bash
# Whitelist a domain
curl -X POST 'http://localhost:19820/rules/network/allow?domain=pypi.org'

# Blacklist a domain
curl -X POST 'http://localhost:19820/rules/network/deny?domain=bad.com'
```

### Add File Rule (Live!)

```bash
# Allow a path
curl -X POST 'http://localhost:19820/rules/file/allow?path=~/downloads/**'

# Block a path
curl -X POST 'http://localhost:19820/rules/file/deny?path=/tmp/dangerous'
```

### Remove Rules

```bash
# Remove network rule
curl -X DELETE http://localhost:19820/rules/network/allow/example.com

# Remove file rule
curl -X DELETE 'http://localhost:19820/rules/file/allow?path=/home/user/old'
```

### List All Rules

```bash
curl -s http://localhost:19820/rules/list | jq .

# Response:
{
  "network": {
    "allowed_domains": ["api.github.com", "pypi.org", ...],
    "denied_domains": ["pastebin.com", ...]
  },
  "file": {
    "allowed_paths": ["/home/user/.openclaw/workspace/**", ...],
    "denied_paths": ["/home/user/.ssh/**", ...]
  }
}
```

---

## 🚨 Emergency Procedures

### Trigger Panic Mode

**Via Dashboard:**
1. Go to http://localhost:19820
2. Enter reason (optional)
3. Click "🚨 PANIC"

**Via API:**
```bash
curl -X POST http://localhost:19820/panic \
  -H "Content-Type: application/json" \
  -d '{"reason": "Security incident detected"}'
```

**What Happens:**
- ❌ All agent operations are immediately blocked
- 🔴 Dashboard shows red banner
- 📋 All checks return "denied"

### Resume from Panic

**Via Dashboard:**
1. Click "Resume" button on the panic banner

**Via API:**
```bash
curl -X POST http://localhost:19820/resume \
  -H "Content-Type: application/json" \
  -d '{"resolved_by": "admin", "reason": "Incident resolved"}'
```

---

## 🎯 Common Use Cases

### Use Case 1: Testing a New Script

Before running a script, check it:

```bash
# Check if script command is safe
curl -X POST http://localhost:19820/check/command \
  -H "Content-Type: application/json" \
  -d '{"command": "bash install.sh"}'
```

### Use Case 2: Whitelisting a New API

AI agent needs to call a new API:

```bash
# Add to whitelist
curl -X POST 'http://localhost:19820/rules/network/allow?domain=api.newservice.com'

# Verify it works
curl -X POST http://localhost:19820/check/network \
  -H "Content-Type: application/json" \
  -d '{"url": "https://api.newservice.com/endpoint"}'
```

### Use Case 3: Scanning Logs for Secrets

Check logs before sharing:

```bash
# Detect secrets in log file
LOG_CONTENT=$(cat debug.log)
curl -X POST http://localhost:19820/detect-secrets \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$LOG_CONTENT\"}"
```

### Use Case 4: Blocking Temporary Malicious Domain

Just discovered a phishing domain:

```bash
# Block it immediately
curl -X POST 'http://localhost:19820/rules/network/deny?domain=phishing-site.xyz'
```

No restart needed - protection is instant!

---

## 📊 Understanding Results

### Command Check Results

**✅ ALLOWED (action: "allow")**
- Command is whitelisted or safe
- Executes without delay

**⏸️ REQUIRES APPROVAL (action: "approve")**
- Command needs human review
- Goes to approval queue
- Dashboard shows pending item

**🛑 BLOCKED (action: "deny")**
- Command is blacklisted or dangerous
- Will not execute
- Reason explains why

### Obfuscation Detection

Commands are scored for obfuscation:

- **None** - Normal command
- **Low** - Minor tricks (empty quotes)
- **Medium** - Moderate obfuscation (requires approval)
- **High** - Heavy obfuscation (blocked)

Examples:
```bash
# None
ls -la

# Low
l""s -la

# Medium
$(echo ls) -la

# High (BLOCKED)
eval $(echo cm0gLXJmIC8K | base64 -d)
```

---

## 🔍 Troubleshooting

### Dashboard Not Loading

```bash
# Check daemon is running
curl http://localhost:19820/status

# Restart if needed
pkill -f uvicorn
cd ~/.openclaw/workspace/agentguard-py
source venv/bin/activate
agentguard daemon start
```

### Rule Not Taking Effect

Rules apply **immediately** - no restart needed. If not working:

1. Check rule was added:
   ```bash
   curl -s http://localhost:19820/rules/list | jq .
   ```

2. Test explicitly:
   ```bash
   curl -X POST http://localhost:19820/check/network \
     -H "Content-Type: application/json" \
     -d '{"url": "http://your-domain.com"}'
   ```

### False Positives

If a safe command is blocked:

1. Check the reason in the dashboard/API response
2. If legitimate, add an exception:
   - For network: Add to allowed domains
   - For files: Add to allowed paths
   - For commands: Contact admin to update rules.yaml

---

## 🎓 Best Practices

### 1. Start Permissive, Then Harden

- Begin with default rules
- Monitor audit log for patterns
- Gradually add stricter rules

### 2. Use Approval Queue for Learning

- Set risky operations to "supervised"
- Review approval queue regularly
- Convert patterns to allow/deny rules

### 3. Test Before Production

Use the Testing tab to:
- Validate commands before running
- Check URLs before allowing
- Scan text for secrets before logging

### 4. Regular Audit Reviews

Weekly:
- Review audit log for anomalies
- Check for new attack patterns
- Update rules as needed

### 5. Document Custom Rules

When adding custom rules via API:
- Document why in a notes file
- Review periodically
- Remove obsolete rules

---

## 📚 Further Reading

- **IMPROVEMENT_SUMMARY.md** - What changed in this version
- **ADVERSARIAL_TEST_REPORT.md** - Security test results
- **README.md** - Full AgentGuard documentation
- **QUICK_START.md** - Quick reference

---

## 💡 Tips & Tricks

### Quick Secret Scan

```bash
# Scan clipboard for secrets (macOS)
pbpaste | curl -X POST http://localhost:19820/detect-secrets \
  -H "Content-Type: application/json" \
  -d @- | jq .
```

### Bulk Domain Whitelist

```bash
# From file
cat domains.txt | while read domain; do
  curl -X POST "http://localhost:19820/rules/network/allow?domain=$domain"
done
```

### Export Current Rules

```bash
# Save current rules
curl -s http://localhost:19820/rules/list > rules-backup.json
```

---

**Questions?** Check the main README.md or visit the dashboard at http://localhost:19820

Last Updated: 2026-03-21  
Version: Enhanced (v1.1)
