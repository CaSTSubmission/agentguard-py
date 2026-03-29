#!/bin/bash
# Enable AgentGuard enforcement in OpenClaw
# This script modifies OpenClaw config to use the AgentGuard shell wrapper

set -e

CONFIG_FILE="$HOME/.openclaw/config.yaml"
WRAPPER_PATH="$HOME/.openclaw/workspace/agentguard-py/bin/agentguard-shell"
BACKUP_FILE="$HOME/.openclaw/config.yaml.backup-before-agentguard"

echo "🛡️  Enabling AgentGuard enforcement..."

# Check if wrapper exists
if [ ! -f "$WRAPPER_PATH" ]; then
    echo "❌ Error: AgentGuard wrapper not found at $WRAPPER_PATH"
    exit 1
fi

# Check if wrapper is executable
if [ ! -x "$WRAPPER_PATH" ]; then
    echo "⚠️  Making wrapper executable..."
    chmod +x "$WRAPPER_PATH"
fi

# Backup existing config
if [ -f "$CONFIG_FILE" ]; then
    echo "📦 Backing up config to: $BACKUP_FILE"
    cp "$CONFIG_FILE" "$BACKUP_FILE"
else
    echo "⚠️  No existing config found at $CONFIG_FILE"
    echo "    Creating new config with AgentGuard settings..."
fi

# Check if config already has AgentGuard enabled
if grep -q "agentguard-shell" "$CONFIG_FILE" 2>/dev/null; then
    echo "ℹ️  AgentGuard already enabled in config"
else
    echo "✏️  Updating OpenClaw config..."
    
    # Create config directory if it doesn't exist
    mkdir -p "$(dirname "$CONFIG_FILE")"
    
    # Add or update agents.exec section
    if [ -f "$CONFIG_FILE" ]; then
        # If config exists, append AgentGuard settings
        cat >> "$CONFIG_FILE" << EOF

# AgentGuard enforcement (added by enable-agentguard.sh)
agents:
  exec:
    shell: $WRAPPER_PATH
    env:
      AGENTGUARD_ORIGINAL_SHELL: /bin/bash
      AGENTGUARD_FAIL_MODE: open
      AGENTGUARD_API: http://localhost:19820
EOF
    else
        # Create new config
        cat > "$CONFIG_FILE" << EOF
# OpenClaw configuration with AgentGuard enforcement

agents:
  exec:
    shell: $WRAPPER_PATH
    env:
      AGENTGUARD_ORIGINAL_SHELL: /bin/bash
      AGENTGUARD_FAIL_MODE: open
      AGENTGUARD_API: http://localhost:19820
EOF
    fi
fi

echo ""
echo "✅ AgentGuard enforcement enabled!"
echo ""
echo "📝 Configuration:"
echo "   Shell wrapper: $WRAPPER_PATH"
echo "   Fail mode: open (allows commands if daemon is down)"
echo "   API endpoint: http://localhost:19820"
echo ""
echo "🔄 Next steps:"
echo "   1. Start AgentGuard daemon: agentguard daemon start"
echo "   2. Restart OpenClaw gateway: openclaw gateway restart"
echo ""
echo "💡 To change fail mode to 'closed' (block if daemon down):"
echo "   Edit $CONFIG_FILE and change AGENTGUARD_FAIL_MODE to 'closed'"
echo ""
echo "🔙 To disable AgentGuard later, run: ./disable-agentguard.sh"
