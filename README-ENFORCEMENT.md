# AgentGuard Enforcement - Setup Guide

This document explains how to enable **automatic enforcement** of AgentGuard security policies in OpenClaw.

## 🎯 What Is Enforcement?

By default, AgentGuard runs as an API service that tools *can* call, but don't *have to*. With enforcement enabled:

- **Every command** OpenClaw executes goes through AgentGuard first
- Commands are checked against your security policies
- Blocked commands never reach the shell
- Supervised commands require human approval

## 🔧 How It Works

A lightweight shell wrapper (`agentguard-shell`) intercepts all commands:

```
OpenClaw exec tool
    ↓
agentguard-shell (wrapper)
    ↓
AgentGuard API check
    ↓
/bin/bash (original shell) ← only if approved
```

**Overhead:** ~5-10ms per command (single HTTP call)

## 📦 Installation

### 1. Enable AgentGuard Enforcement

```bash
cd ~/.openclaw/workspace/agentguard-py/bin
./enable-agentguard.sh
```

This script:
- Backs up your OpenClaw config
- Configures OpenClaw to use the wrapper shell
- Sets fail mode to "open" (allows commands if daemon is down)

### 2. Start AgentGuard Daemon

```bash
agentguard daemon start
```

### 3. Restart OpenClaw

```bash
openclaw gateway restart
```

**Done!** All commands now pass through AgentGuard.

---

## 🔓 Disabling AgentGuard

To remove enforcement:

```bash
cd ~/.openclaw/workspace/agentguard-py/bin
./disable-agentguard.sh
```

This restores your original OpenClaw config from backup.

Then restart OpenClaw:

```bash
openclaw gateway restart
```

---

## ⚙️ Configuration

### Fail Modes

Edit `~/.openclaw/config.yaml`:

```yaml
agents:
  exec:
    env:
      AGENTGUARD_FAIL_MODE: open   # or "closed"
```

- **`open`** (default): Allow commands if AgentGuard daemon is down
- **`closed`**: Block all commands if daemon is unreachable

### Custom API Endpoint

```yaml
agents:
  exec:
    env:
      AGENTGUARD_API: http://localhost:19820
```

### Different Shell

```yaml
agents:
  exec:
    env:
      AGENTGUARD_ORIGINAL_SHELL: /bin/zsh  # or /bin/fish, etc.
```

---

## 🧪 Testing

### Test 1: Verify Wrapper Is Active

```bash
# This should show the wrapper path
grep -A 5 "agents:" ~/.openclaw/config.yaml
```

### Test 2: Check Daemon Status

```bash
agentguard status
```

Should show "Daemon: running"

### Test 3: Test Command Blocking

Add a deny rule to `config/rules.yaml`:

```yaml
command_rules:
  blacklist:
    - pattern: "echo test123"
      action: deny
      reason: "Test rule"
```

Then from OpenClaw, try:

```
/exec echo test123
```

Should be blocked with AgentGuard message.

---

## 🔍 Troubleshooting

### Commands Not Being Checked?

1. Check if wrapper is configured:
   ```bash
   grep agentguard-shell ~/.openclaw/config.yaml
   ```

2. Verify OpenClaw restarted:
   ```bash
   openclaw gateway status
   ```

3. Check wrapper is executable:
   ```bash
   ls -la ~/.openclaw/workspace/agentguard-py/bin/agentguard-shell
   ```

### Daemon Connection Failures?

- Check daemon is running: `agentguard status`
- Check port is open: `curl http://localhost:19820/status`
- Review logs: `~/.agentguard-py/logs/daemon.log`

### All Commands Being Blocked?

- Check fail mode in config (might be "closed" with daemon down)
- Verify rules aren't too restrictive in `config/rules.yaml`

---

## 🛡️ Security Notes

### What's Protected

✅ Shell commands via OpenClaw `exec` tool  
✅ Scripts run through OpenClaw  
✅ Subprocess calls initiated by shell commands

### What's NOT Protected

❌ Direct Python `subprocess` calls in OpenClaw code  
❌ System calls outside OpenClaw's execution path  
❌ File operations (unless you add file path checking)

For deeper protection, consider:
- Adding file operation hooks
- Implementing LD_PRELOAD interception
- Running OpenClaw in a proper container/sandbox

---

## 📚 Files

- **Wrapper**: `~/.openclaw/workspace/agentguard-py/bin/agentguard-shell`
- **Enable script**: `~/.openclaw/workspace/agentguard-py/bin/enable-agentguard.sh`
- **Disable script**: `~/.openclaw/workspace/agentguard-py/bin/disable-agentguard.sh`
- **OpenClaw config**: `~/.openclaw/config.yaml`
- **Config backup**: `~/.openclaw/config.yaml.backup-before-agentguard`

---

## 🤝 Integration with OpenClaw

This enforcement layer is **completely external** to OpenClaw:

- No OpenClaw code modifications
- No custom forks needed
- Easy to add/remove
- Survives OpenClaw updates

The wrapper approach is lightweight, transparent, and reversible.

---

For more details on AgentGuard features, see the main [README.md](../README.md).
