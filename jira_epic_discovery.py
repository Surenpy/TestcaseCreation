"""
Jira Epic Discovery Tool
Helps identify available epics and projects in your Jira instance
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

JIRA_BASE = os.getenv("JIRA_BASE")
JIRA_USER = os.getenv("JIRA_USER") 
JIRA_TOKEN = os.getenv("JIRA_TOKEN")

def discover_jira_projects():
    """Discover available projects in Jira"""
    print("🔍 Discovering available Jira projects...")
    
    try:
        base_url = JIRA_BASE.rstrip('/')
        url = f"{base_url}/rest/api/3/project"
        
        r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), timeout=30)
        r.raise_for_status()
        
        projects = r.json()
        
        print(f"\n📁 Found {len(projects)} accessible projects:")
        for project in projects[:10]:  # Show first 10 projects
            print(f"   - {project['key']}: {project['name']} ({project.get('projectTypeKey', 'unknown')} project)")
        
        if len(projects) > 10:
            print(f"   ... and {len(projects) - 10} more projects")
            
        return [p['key'] for p in projects]
        
    except Exception as e:
        print(f"❌ Error discovering projects: {e}")
        return []

def find_epics_in_project(project_key: str, limit: int = 10):
    """Find epics in a specific project"""
    print(f"\n🔍 Searching for epics in project {project_key}...")
    
    try:
        base_url = JIRA_BASE.rstrip('/')
        
        # Try multiple JQL queries to find epics
        jql_queries = [
            f'project = {project_key} AND issuetype = Epic',
            f'project = {project_key} AND type = Epic',
            f'project = {project_key} AND issueType in (Epic)',
            f'project = {project_key} ORDER BY created DESC'  # Get recent issues
        ]
        
        for jql in jql_queries:
            try:
                print(f"   Trying JQL: {jql}")
                
                # Try both API endpoints
                for endpoint in [f"{base_url}/rest/api/3/search", f"{base_url}/rest/api/3/search/jql"]:
                    try:
                        params = {
                            "jql": jql,
                            "maxResults": limit,
                            "fields": "key,summary,issuetype,status,created"
                        }
                        
                        r = requests.get(endpoint, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
                        
                        if r.status_code == 200:
                            data = r.json()
                            issues = data.get('issues', [])
                            
                            if issues:
                                print(f"   ✅ Found {len(issues)} issues:")
                                epics_found = []
                                
                                for issue in issues:
                                    issue_key = issue['key']
                                    summary = issue['fields']['summary']
                                    issue_type = issue['fields']['issuetype']['name']
                                    status = issue['fields']['status']['name']
                                    
                                    print(f"      - {issue_key}: {summary}")
                                    print(f"        Type: {issue_type}, Status: {status}")
                                    
                                    if issue_type.lower() == 'epic':
                                        epics_found.append(issue_key)
                                
                                if epics_found:
                                    return epics_found
                                else:
                                    print(f"      ℹ️  No epics found in this batch")
                            else:
                                print(f"      ⚪ No issues found")
                        elif r.status_code == 410:
                            continue  # Try next endpoint
                        else:
                            print(f"      ❌ Query failed: {r.status_code}")
                            
                    except Exception as e:
                        continue  # Try next endpoint
                        
            except Exception as e:
                print(f"   ❌ JQL query failed: {e}")
                continue
                
        print(f"   ⚠️  No epics found in project {project_key}")
        return []
        
    except Exception as e:
        print(f"❌ Error searching project {project_key}: {e}")
        return []

def test_epic_access(epic_key: str):
    """Test if a specific epic key is accessible"""
    print(f"\n🔍 Testing access to epic {epic_key}...")
    
    try:
        base_url = JIRA_BASE.rstrip('/')
        url = f"{base_url}/rest/api/3/issue/{epic_key}"
        params = {"fields": "key,summary,issuetype,status"}
        
        r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
        
        if r.status_code == 200:
            issue = r.json()
            print(f"   ✅ Epic found: {issue['key']}")
            print(f"      Title: {issue['fields']['summary']}")
            print(f"      Type: {issue['fields']['issuetype']['name']}")
            print(f"      Status: {issue['fields']['status']['name']}")
            return True
        elif r.status_code == 404:
            print(f"   ❌ Epic {epic_key} not found (404)")
            return False
        elif r.status_code == 403:
            print(f"   ❌ No permission to access {epic_key} (403)")
            return False
        else:
            print(f"   ❌ Error accessing {epic_key}: {r.status_code} - {r.text[:100]}")
            return False
            
    except Exception as e:
        print(f"❌ Error testing epic {epic_key}: {e}")
        return False

def main():
    """Main discovery function"""
    print("=" * 60)
    print("JIRA EPIC DISCOVERY TOOL")
    print("=" * 60)
    print(f"Jira Base: {JIRA_BASE}")
    print(f"User: {JIRA_USER}")
    
    if not all([JIRA_BASE, JIRA_USER, JIRA_TOKEN]):
        print("❌ Missing Jira credentials. Check JIRA_BASE, JIRA_USER, JIRA_TOKEN in .env")
        return
    
    # 1. Discover projects
    project_keys = discover_jira_projects()
    
    if not project_keys:
        print("❌ No projects found or accessible")
        return
    
    # 2. Test the problematic epic
    test_epic_access("SCRUM-2")
    
    # 3. Find epics in the first few projects
    print("\n" + "=" * 60)
    print("SEARCHING FOR EPICS IN PROJECTS")
    print("=" * 60)
    
    all_epics = []
    for project_key in project_keys[:5]:  # Check first 5 projects
        epics = find_epics_in_project(project_key, limit=5)
        all_epics.extend(epics)
    
    # 4. Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    if all_epics:
        print(f"✅ Found {len(all_epics)} epics across your projects:")
        for epic in all_epics:
            print(f"   - {epic}")
        
        print(f"\n💡 Try using one of these epics instead of SCRUM-2:")
        print(f"   python zephyr_agent_epic_to_tc_reviewable.py epic {all_epics[0]}")
        
    else:
        print("⚠️  No epics found in accessible projects")
        print("   This could mean:")
        print("   - Your projects use different issue types")
        print("   - Epics are named differently in your instance")
        print("   - You might need different permissions")
        
        print(f"\n💡 Try browsing issues in your projects:")
        for project_key in project_keys[:3]:
            print(f"   python zephyr_agent_epic_to_tc_reviewable.py draft {project_key}-1")

if __name__ == "__main__":
    main()