"""
Simple Issue Finder
Finds any accessible issues to test with
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

def find_any_accessible_issues():
    """Find any issues we can access for testing"""
    
    JIRA_BASE = os.getenv("JIRA_BASE", "").rstrip('/')
    JIRA_USER = os.getenv("JIRA_USER")
    JIRA_TOKEN = os.getenv("JIRA_TOKEN")
    
    print("🔍 Searching for any accessible issues...")
    
    # Try different approaches
    approaches = [
        # Try direct issue access with common patterns
        {"method": "direct", "keys": ["SCRUM-1", "PROJ-1", "TEST-1", "DEV-1", "WORK-1"]},
        
        # Try recent issues search if available
        {"method": "recent", "endpoint": "/rest/api/2/search", "jql": "ORDER BY updated DESC"},
        {"method": "recent", "endpoint": "/rest/api/3/search", "jql": "ORDER BY updated DESC"},
    ]
    
    for approach in approaches:
        print(f"\n📋 Trying approach: {approach['method']}")
        
        if approach["method"] == "direct":
            # Try direct issue access
            for key in approach["keys"]:
                try:
                    url = f"{JIRA_BASE}/rest/api/3/issue/{key}"
                    r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), timeout=10)
                    
                    if r.status_code == 200:
                        issue = r.json()
                        print(f"   ✅ Found issue: {key}")
                        print(f"      Title: {issue['fields']['summary']}")
                        print(f"      Type: {issue['fields']['issuetype']['name']}")
                        return key
                    elif r.status_code == 404:
                        print(f"   ❌ {key} not found")
                    else:
                        print(f"   ⚠️  {key}: {r.status_code}")
                        
                except Exception as e:
                    print(f"   ❌ {key} error: {e}")
        
        elif approach["method"] == "recent":
            # Try search for recent issues
            try:
                params = {"jql": approach["jql"], "maxResults": 5}
                r = requests.get(f"{JIRA_BASE}{approach['endpoint']}", 
                               auth=(JIRA_USER, JIRA_TOKEN), 
                               params=params, 
                               timeout=10)
                
                if r.status_code == 200:
                    data = r.json()
                    issues = data.get('issues', [])
                    
                    if issues:
                        print(f"   ✅ Found {len(issues)} recent issues:")
                        for issue in issues:
                            key = issue['key']
                            summary = issue['fields']['summary']
                            issue_type = issue['fields']['issuetype']['name']
                            print(f"      - {key}: {summary[:50]}... ({issue_type})")
                        
                        # Return the first issue key
                        return issues[0]['key']
                    else:
                        print(f"   ⚪ No issues found")
                else:
                    print(f"   ❌ Search failed: {r.status_code}")
                    
            except Exception as e:
                print(f"   ❌ Search error: {e}")
    
    print(f"\n⚠️  No accessible issues found")
    return None

def suggest_demo_mode():
    """Suggest using demo mode"""
    print(f"\n" + "=" * 60)
    print("DEMO MODE SUGGESTION")
    print("=" * 60)
    
    print("Since we can't find accessible issues in your Jira instance,")
    print("let's test the coverage analysis with your existing files:")
    print()
    print("✅ You already have generated test case files from earlier:")
    print("   - output/generation_report_SCRUM_2_20251005T204356Z.json")
    print("   - output/test_cases_SCRUM_2_20251005T204356Z.json")
    print()
    print("🎯 Let's use these to demonstrate the coverage analysis:")
    print("   python coverage_analyzer.py \\")
    print("     output/generation_report_SCRUM_2_20251005T204356Z.json \\")
    print("     output/test_cases_SCRUM_2_20251005T204356Z.json \\")
    print("     SCRUM-2")
    print()
    print("📊 This will generate comprehensive coverage reports even")
    print("   without live Jira access!")

if __name__ == "__main__":
    issue_key = find_any_accessible_issues()
    
    if issue_key:
        print(f"\n🎉 Success! You can test with issue: {issue_key}")
        print(f"\n💡 Try this command:")
        print(f"   python zephyr_agent_epic_to_tc_reviewable.py draft {issue_key}")
    else:
        suggest_demo_mode()