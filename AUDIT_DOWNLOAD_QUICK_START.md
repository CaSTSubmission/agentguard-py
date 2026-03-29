# Audit Log Download - Quick Start Guide

## 🚀 Getting Started

### Start AgentGuard Server

```bash
cd /home/amadeus/.openclaw/workspace/agentguard-py
source venv/bin/activate
agentguard start
```

The server will start on `http://localhost:19820`

---

## 📥 Method 1: Download from Dashboard (Easiest)

### Step 1: Open Dashboard
Navigate to: **http://localhost:19820**

### Step 2: Go to Audit Log Section
Scroll down to the "📜 Audit Log" card

### Step 3: Choose Download Method

#### Option A: Quick Download (All Logs)
1. Click **"📥 Download JSON"** button
2. File downloads immediately
3. That's it!

#### Option B: Filtered Download
1. Expand the **"Download Filters"** section
2. Set your filters:
   - **Start Date/Time**: Pick starting point (optional)
   - **End Date/Time**: Pick ending point (optional)
   - **Action Type**: Select specific action (optional)
   - **Result**: Select specific result (optional)
3. Click **"📥 Download Filtered Logs"**
4. File downloads with only matching records

### Clear Filters
Click **"Clear Filters"** to reset all filter inputs

---

## 💻 Method 2: Download via API/cURL

### Basic Download
```bash
curl -O -J "http://localhost:19820/audit/download"
```

### Last 24 Hours
```bash
START=$(date -d '24 hours ago' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START"
```

### Last Week
```bash
START=$(date -d '7 days ago' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START"
```

### Specific Date Range
```bash
# March 20, 2026 to March 21, 2026
START=$(date -d '2026-03-20 00:00:00' +%s)
END=$(date -d '2026-03-21 23:59:59' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START&end_time=$END"
```

### Filter by Action Type
```bash
# Only command executions
curl -O -J "http://localhost:19820/audit/download?action=command_exec"

# Only file writes
curl -O -J "http://localhost:19820/audit/download?action=file_write"

# Only network requests
curl -O -J "http://localhost:19820/audit/download?action=network_request"
```

### Filter by Result
```bash
# Only denied operations
curl -O -J "http://localhost:19820/audit/download?result=denied"

# Only allowed operations
curl -O -J "http://localhost:19820/audit/download?result=allowed"

# Only approved operations
curl -O -J "http://localhost:19820/audit/download?result=approved"
```

### Combined Filters
```bash
# Denied commands from last week
START=$(date -d '7 days ago' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START&action=command_exec&result=denied"
```

### With Session ID
```bash
curl -O -J "http://localhost:19820/audit/download?session_id=sess_abc123"
```

---

## 🐍 Method 3: Download via Python

### Install requests (if needed)
```bash
pip install requests
```

### Basic Script
```python
import requests
import json

response = requests.get('http://localhost:19820/audit/download')
data = response.json()

# Save to file
with open('audit_export.json', 'w') as f:
    json.dump(data, f, indent=2)

print(f"Downloaded {data['export_metadata']['total_records']} logs")
```

### With Time Filtering
```python
from datetime import datetime, timedelta

# Last 24 hours
start_time = (datetime.now() - timedelta(days=1)).timestamp()

response = requests.get(
    'http://localhost:19820/audit/download',
    params={'start_time': start_time}
)

data = response.json()
with open('last_24h.json', 'w') as f:
    json.dump(data, f, indent=2)
```

### With Multiple Filters
```python
from datetime import datetime, timedelta

# Denied commands from last week
params = {
    'start_time': (datetime.now() - timedelta(days=7)).timestamp(),
    'action': 'command_exec',
    'result': 'denied'
}

response = requests.get(
    'http://localhost:19820/audit/download',
    params=params
)

data = response.json()
print(f"Found {len(data['logs'])} denied commands")

# Print samples
for log in data['logs'][:5]:
    print(f"- {log['operation']}")
    print(f"  Reason: {log['reason']}")
```

---

## 📊 Understanding the Output

### JSON Structure
```json
{
  "export_metadata": {
    "exported_at": "2026-03-21T04:30:00",
    "total_records": 42,
    "filters": {
      "start_time": 1710979200.0,
      "end_time": null,
      "action": "command_exec",
      "result": "denied",
      "session_id": null
    }
  },
  "logs": [
    {
      "id": 123,
      "timestamp": 1711050123.45,
      "action": "command_exec",
      "result": "denied",
      "operation": "rm -rf /important",
      "reason": "Dangerous delete operation",
      "details": "{}",
      "session_id": "sess_xyz",
      "agent_id": "agent_abc"
    }
  ]
}
```

### Fields Explained

**export_metadata:**
- `exported_at`: When the export was created
- `total_records`: Number of logs in this export
- `filters`: What filters were applied (null = no filter)

**logs:** Array of audit log entries
- `id`: Database record ID
- `timestamp`: Unix timestamp (seconds since epoch)
- `action`: Type of action (see Action Types below)
- `result`: Result of the action (see Results below)
- `operation`: The actual command/path/URL that was checked
- `reason`: Why it was allowed/denied
- `details`: Additional JSON data (usually empty `{}`)
- `session_id`: Session identifier
- `agent_id`: Agent identifier

### Action Types
- `command_exec`: Shell command execution
- `file_read`: File read access
- `file_write`: File write access
- `network_request`: Network/HTTP request
- `skill_check`: Skill verification
- `panic_trigger`: Panic mode activated
- `approval_approve`: Manual approval granted
- `approval_deny`: Manual approval denied
- `rule_deny`: Rule-based denial

### Result Types
- `allowed`: Operation was permitted
- `denied`: Operation was blocked
- `approved`: Required approval and was approved
- `pending`: Awaiting approval
- `error`: Error occurred during check

---

## 🧪 Testing

### Run Test Suite
```bash
cd /home/amadeus/.openclaw/workspace/agentguard-py
python3 test_audit_download.py
```

This will:
1. Check if server is running
2. Test downloading all logs
3. Test time-based filtering
4. Test action-based filtering
5. Test combined filters
6. Create sample export files

---

## 📝 Common Use Cases

### Security Audit
Export all denied operations from last month for review:
```bash
START=$(date -d '30 days ago' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START&result=denied"
```

### Compliance Report
Export all operations from specific date range:
```bash
START=$(date -d '2026-03-01' +%s)
END=$(date -d '2026-03-31' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START&end_time=$END"
```

### Incident Investigation
Export all logs from a specific session:
```bash
curl -O -J "http://localhost:19820/audit/download?session_id=sess_incident_123"
```

### Daily Backup
Automated daily export (add to crontab):
```bash
#!/bin/bash
DATE=$(date +%Y%m%d)
START=$(date -d '1 day ago' +%s)
curl -o "/backups/audit_$DATE.json" "http://localhost:19820/audit/download?start_time=$START"
```

---

## 🔧 Tips & Tricks

### Convert Timestamp to Human Readable
```python
from datetime import datetime

timestamp = 1711050123.45
readable = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
print(readable)  # 2026-03-21 14:15:23
```

### Filter Downloaded JSON with jq
```bash
# Count denied operations
cat audit_export.json | jq '.logs[] | select(.result == "denied") | .operation'

# Get unique action types
cat audit_export.json | jq '.logs[].action' | sort -u

# Find commands containing "rm"
cat audit_export.json | jq '.logs[] | select(.operation | contains("rm"))'
```

### Import into Pandas
```python
import pandas as pd
import json

with open('audit_export.json') as f:
    data = json.load(f)

df = pd.DataFrame(data['logs'])
print(df['action'].value_counts())
print(df[df['result'] == 'denied'])
```

---

## ❓ Troubleshooting

### Server Not Running
```
Error: Cannot connect to http://localhost:19820
```
**Solution:** Start the server with `agentguard start`

### Empty Logs
```json
{"export_metadata": {"total_records": 0}, "logs": []}
```
**Possible causes:**
1. No logs match your filters (try removing filters)
2. Database is empty (run some operations first)
3. Time range is outside available data

### Browser Not Downloading
**Solution:** 
1. Check browser console for errors (F12)
2. Try direct API access: `http://localhost:19820/audit/download`
3. Verify server is running on port 19820

---

## 📚 Related Documentation

- Main Feature Documentation: `AUDIT_DOWNLOAD_FEATURE.md`
- AgentGuard User Guide: `USER_GUIDE.md`
- API Documentation: Check `/api` endpoint

---

**Last Updated:** 2026-03-21  
**Feature Version:** 1.0
