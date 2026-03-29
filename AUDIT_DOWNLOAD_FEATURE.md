# Audit Log Download Feature

## Overview

Added a new audit log download feature to AgentGuard that allows users to export audit logs in JSON format with flexible time-based filtering directly from the dashboard.

## Changes Made

### 1. Backend API Endpoint (`agentguard/api.py`)

**New endpoint:** `GET /audit/download`

**Query Parameters:**
- `start_time` (optional): Unix timestamp - filter logs after this time
- `end_time` (optional): Unix timestamp - filter logs before this time  
- `action` (optional): Filter by action type (e.g., `command_exec`, `file_read`)
- `result` (optional): Filter by result (e.g., `allowed`, `denied`)
- `session_id` (optional): Filter by session ID

**Response:**
- JSON file download with metadata and filtered audit logs
- Filename format: `agentguard_audit_YYYYMMDD_HHMMSS.json`
- Proper `Content-Disposition` header for browser download

**Example JSON structure:**
```json
{
  "export_metadata": {
    "exported_at": "2026-03-21T04:15:00",
    "total_records": 142,
    "filters": {
      "start_time": 1710979200.0,
      "end_time": 1711065600.0,
      "action": "command_exec",
      "result": "denied",
      "session_id": null
    }
  },
  "logs": [
    {
      "id": 1,
      "timestamp": 1711050123.45,
      "action": "command_exec",
      "result": "denied",
      "operation": "rm -rf /",
      "reason": "Dangerous command pattern matched",
      "details": "{}",
      "session_id": "sess_123",
      "agent_id": "agent_456"
    }
    // ... more logs
  ]
}
```

### 2. Frontend UI (`agentguard/dashboard/index-enhanced.html`)

**Added UI components:**

1. **Quick Download Button**: Download all logs without filters
2. **Filter Section** with:
   - Start Date/Time picker (datetime-local input)
   - End Date/Time picker (datetime-local input)
   - Action Type dropdown (all action types)
   - Result dropdown (all result types)
3. **Download Filtered Button**: Download with current filter values
4. **Clear Filters Button**: Reset all filter inputs

**Visual Integration:**
- Placed in the Audit Log card header for easy access
- Collapsible filter section with clean styling
- Matches existing AgentGuard dashboard design language

### 3. Frontend JavaScript (`agentguard/dashboard/app-enhanced.js`)

**New functions:**

1. `downloadAuditLog(filtered)`: Main download function
   - Constructs API URL with filters when `filtered=true`
   - Converts datetime-local inputs to Unix timestamps
   - Handles blob download with proper filename extraction
   - Shows success feedback with green checkmark

2. `clearDownloadFilters()`: Resets all filter inputs

**Features:**
- Automatic filename extraction from `Content-Disposition` header
- Visual feedback on successful download
- Error handling with user-friendly alerts
- Converts human-readable datetime to Unix timestamps automatically

## Usage

### From Dashboard

1. **Quick Download (All Logs):**
   - Click "📥 Download JSON" button in Audit Log section
   - Downloads all audit logs immediately

2. **Filtered Download:**
   - Expand the "Download Filters" section
   - Set desired filters:
     - Start/End time: Pick from datetime picker
     - Action: Select specific action type
     - Result: Select specific result type
   - Click "📥 Download Filtered Logs"
   - Downloads only matching logs

3. **Clear Filters:**
   - Click "Clear Filters" to reset all inputs

### From API (cURL)

```bash
# Download all logs
curl -O -J "http://localhost:19820/audit/download"

# Download logs from last 24 hours
START=$(date -d '24 hours ago' +%s)
curl -O -J "http://localhost:19820/audit/download?start_time=$START"

# Download denied command executions from specific time range
curl -O -J "http://localhost:19820/audit/download?action=command_exec&result=denied&start_time=1710979200&end_time=1711065600"

# Download with session filter
curl -O -J "http://localhost:19820/audit/download?session_id=sess_abc123"
```

### From Python

```python
import requests
from datetime import datetime, timedelta

# Download last week's logs
start_time = (datetime.now() - timedelta(days=7)).timestamp()
params = {
    'start_time': start_time,
    'action': 'command_exec',
    'result': 'denied'
}

response = requests.get('http://localhost:19820/audit/download', params=params)

if response.ok:
    with open('audit_export.json', 'wb') as f:
        f.write(response.content)
    print(f"Downloaded {len(response.json()['logs'])} logs")
```

## Benefits

1. **Forensics & Compliance**: Export logs for security audits
2. **Analysis**: Process logs with external tools (pandas, jq, etc.)
3. **Backup**: Archive historical audit data
4. **Reporting**: Generate compliance reports from filtered data
5. **Debugging**: Share specific log segments with support/team
6. **Integration**: Feed logs into SIEM or monitoring systems

## Technical Details

- **No pagination needed**: Uses high limit (100,000) for export queries
- **Efficient filtering**: Leverages SQLite indexes on timestamp, action, result
- **Memory efficient**: Streams response as blob download
- **Time zone aware**: Frontend handles local time, backend uses UTC timestamps
- **UTF-8 safe**: Proper encoding for international characters in reasons/details

## Testing

Start the AgentGuard server:
```bash
cd /home/amadeus/.openclaw/workspace/agentguard-py
source venv/bin/activate
agentguard start
```

Access dashboard at: http://localhost:19820

Test the download:
1. Generate some audit logs (run commands, check files)
2. Open Audit Log section
3. Click "Download JSON" - should download immediately
4. Set filters and click "Download Filtered Logs"
5. Open downloaded JSON files to verify content

## Future Enhancements

Potential improvements:
- [ ] CSV export format option
- [ ] Scheduled exports via cron
- [ ] Email delivery of exports
- [ ] Streaming download for very large datasets
- [ ] Compressed export (gzip)
- [ ] Pre-defined filter templates (last 24h, last week, etc.)
- [ ] Export history tracking
- [ ] Multi-session filtering (comma-separated IDs)

## Files Modified

1. `/home/amadeus/.openclaw/workspace/agentguard-py/agentguard/api.py`
   - Added `/audit/download` endpoint

2. `/home/amadeus/.openclaw/workspace/agentguard-py/agentguard/dashboard/index-enhanced.html`
   - Added download buttons and filter UI

3. `/home/amadeus/.openclaw/workspace/agentguard-py/agentguard/dashboard/app-enhanced.js`
   - Added `downloadAuditLog()` and `clearDownloadFilters()` functions
   - Added event listeners for new buttons

## Version

- **Feature Version**: 1.0
- **Date Added**: 2026-03-21
- **AgentGuard Version**: 1.1+ (Enhanced Edition)

---

**Note**: This feature requires the AgentGuard daemon to be running on port 19820 (default).
