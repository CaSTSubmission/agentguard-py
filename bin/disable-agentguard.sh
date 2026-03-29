#!/bin/bash
# Disable AgentGuard enforcement in OpenClaw
# This script restores the original shell configuration

set -e

CONFIG_FILE="$HOME/.openclaw/config.yaml"
BACKUP_FILE="$HOME/.openclaw/config.yaml.backup-before-agentguard"

echo "🔓 Disabling AgentGuard enforcement..."

# Check if backup exists
if [ ! -f "$BACKUP_FILE" ]; then
    echo "⚠️  No backup found at $BACKUP_FILE"
    echo "    Will manually remove AgentGuard configuration..."
    
    if [ ! -f "$CONFIG_FILE" ]; then
        echo "❌ Error: No config file found at $CONFIG_FILE"
        exit 1
    fi
    
    # Create a backup now before modifying
    cp "$CONFIG_FILE" "$CONFIG_FILE.backup-$(date +%Y%m%d-%H%M%S)"
    echo "📦 Created backup of current config"
    
    # Remove AgentGuard section using sed/awk
    echo "✏️  Removing AgentGuard configuration..."
    
    # Create temp file without AgentGuard section
    awk '
        /^# AgentGuard enforcement/ { skip=1; next }
        /^agents:/ && skip { 
            # Skip until we find next top-level section or EOF
            in_agents=1
            next
        }
        in_agents && /^[a-z]/ && !/^  / { 
            # Found next top-level section
            in_agents=0
            skip=0
        }
        in_agents { next }
        !skip { print }
    ' "$CONFIG_FILE" > "$CONFIG_FILE.tmp"
    
    mv "$CONFIG_FILE.tmp" "$CONFIG_FILE"
    
else
    echo "📦 Restoring config from backup: $BACKUP_FILE"
    cp "$BACKUP_FILE" "$CONFIG_FILE"
    echo "✅ Config restored"
fi

echo ""
echo "✅ AgentGuard enforcement disabled!"
echo ""
echo "🔄 Next steps:"
echo "   1. Restart OpenClaw gateway: openclaw gateway restart"
echo "   2. (Optional) Stop AgentGuard daemon: agentguard daemon stop"
echo ""
echo "💡 Config file location: $CONFIG_FILE"
echo ""
echo "🔙 To re-enable AgentGuard later, run: ./enable-agentguard.sh"
