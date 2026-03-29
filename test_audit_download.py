#!/usr/bin/env python3
"""
Test script for AgentGuard audit log download feature
"""

import requests
import json
from datetime import datetime, timedelta
import sys

API_BASE = "http://localhost:19820"

def test_download_all():
    """Test downloading all audit logs"""
    print("\n🧪 Test 1: Download all audit logs")
    print("=" * 60)
    
    try:
        response = requests.get(f"{API_BASE}/audit/download")
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Success!")
            print(f"   Total records: {data['export_metadata']['total_records']}")
            print(f"   Exported at: {data['export_metadata']['exported_at']}")
            
            if data['logs']:
                print(f"   Sample log: {data['logs'][0]['action']} - {data['logs'][0]['result']}")
            
            # Save to file
            filename = f"test_export_all_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"   Saved to: {filename}")
            return True
        else:
            print(f"❌ Failed with status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_download_time_filtered():
    """Test downloading logs with time filter"""
    print("\n🧪 Test 2: Download logs from last 24 hours")
    print("=" * 60)
    
    try:
        start_time = (datetime.now() - timedelta(days=1)).timestamp()
        
        response = requests.get(
            f"{API_BASE}/audit/download",
            params={'start_time': start_time}
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Success!")
            print(f"   Total records: {data['export_metadata']['total_records']}")
            print(f"   Filter: start_time = {start_time}")
            print(f"   (since {datetime.fromtimestamp(start_time).isoformat()})")
            
            # Save to file
            filename = f"test_export_24h_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"   Saved to: {filename}")
            return True
        else:
            print(f"❌ Failed with status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_download_action_filtered():
    """Test downloading logs filtered by action type"""
    print("\n🧪 Test 3: Download only command_exec logs")
    print("=" * 60)
    
    try:
        response = requests.get(
            f"{API_BASE}/audit/download",
            params={'action': 'command_exec'}
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Success!")
            print(f"   Total records: {data['export_metadata']['total_records']}")
            print(f"   Filter: action = command_exec")
            
            # Verify all logs are command_exec
            if data['logs']:
                actions = set(log['action'] for log in data['logs'])
                print(f"   Unique actions in result: {actions}")
                
                if actions == {'command_exec'}:
                    print(f"   ✅ Filter working correctly!")
                else:
                    print(f"   ⚠️  Filter may not be working - found other actions")
            
            # Save to file
            filename = f"test_export_commands_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"   Saved to: {filename}")
            return True
        else:
            print(f"❌ Failed with status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_download_combined_filters():
    """Test downloading logs with multiple filters"""
    print("\n🧪 Test 4: Download denied commands from last week")
    print("=" * 60)
    
    try:
        start_time = (datetime.now() - timedelta(days=7)).timestamp()
        
        response = requests.get(
            f"{API_BASE}/audit/download",
            params={
                'start_time': start_time,
                'action': 'command_exec',
                'result': 'denied'
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Success!")
            print(f"   Total records: {data['export_metadata']['total_records']}")
            print(f"   Filters:")
            print(f"     - start_time: {datetime.fromtimestamp(start_time).isoformat()}")
            print(f"     - action: command_exec")
            print(f"     - result: denied")
            
            # Show some examples if available
            if data['logs']:
                print(f"\n   Sample denied commands:")
                for log in data['logs'][:3]:
                    print(f"     - {log['operation']}")
                    print(f"       Reason: {log['reason']}")
            
            # Save to file
            filename = f"test_export_denied_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"   Saved to: {filename}")
            return True
        else:
            print(f"❌ Failed with status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def check_server():
    """Check if AgentGuard server is running"""
    print("\n🔍 Checking AgentGuard server status...")
    print("=" * 60)
    
    try:
        response = requests.get(f"{API_BASE}/api", timeout=2)
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Server is running")
            print(f"   Name: {data.get('name')}")
            print(f"   Version: {data.get('version')}")
            print(f"   Status: {data.get('status')}")
            return True
        else:
            print(f"❌ Server returned status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"❌ Cannot connect to {API_BASE}")
        print(f"\nPlease start AgentGuard server:")
        print(f"  cd /home/amadeus/.openclaw/workspace/agentguard-py")
        print(f"  source venv/bin/activate")
        print(f"  agentguard start")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("  AgentGuard Audit Download Feature Tests")
    print("=" * 60)
    
    # Check server
    if not check_server():
        sys.exit(1)
    
    # Run tests
    results = []
    results.append(("Download All", test_download_all()))
    results.append(("Time Filter", test_download_time_filtered()))
    results.append(("Action Filter", test_download_action_filtered()))
    results.append(("Combined Filters", test_download_combined_filters()))
    
    # Summary
    print("\n" + "=" * 60)
    print("  Test Summary")
    print("=" * 60)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {name}")
    
    total = len(results)
    passed = sum(1 for _, p in results if p)
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print("\n⚠️  Some tests failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
