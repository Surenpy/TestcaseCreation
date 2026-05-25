"""
Jira Connection Diagnostic Tool
Tests basic Jira connectivity and authentication
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

JIRA_BASE = os.getenv("JIRA_BASE")
JIRA_USER = os.getenv("JIRA_USER") 
JIRA_TOKEN = os.getenv("JIRA_TOKEN")

def test_jira_connection():
    """Test basic Jira connection and authentication"""
    print("=" * 60)
    print("JIRA CONNECTION DIAGNOSTIC")
    print("=" * 60)
    
    print("Configuration:")
    print(f"  JIRA_BASE: {JIRA_BASE}")
    print(f"  JIRA_USER: {JIRA_USER}")
    print(f"  JIRA_TOKEN: {'*' * len(JIRA_TOKEN) if JIRA_TOKEN else 'NOT SET'}")
    
    if not all([JIRA_BASE, JIRA_USER, JIRA_TOKEN]):
        print("\n❌ Missing configuration. Please check your .env file.")
        return False
    
    base_url = JIRA_BASE.rstrip('/')
    
    # Test 1: Basic connectivity
    print(f"\n🔍 Test 1: Basic connectivity to {base_url}")
    try:
        r = requests.get(f"{base_url}/status", timeout=10)
        print(f"   Status endpoint: {r.status_code}")
        if r.status_code == 200:
            print("   ✅ Jira instance is reachable")
        else:
            print(f"   ⚠️  Unexpected status: {r.status_code}")
    except Exception as e:
        print(f"   ❌ Connection failed: {e}")
        return False
    
    # Test 2: Authentication with myself endpoint
    print(f"\n🔍 Test 2: Authentication test")
    try:
        r = requests.get(f"{base_url}/rest/api/3/myself", 
                        auth=(JIRA_USER, JIRA_TOKEN), 
                        timeout=30)
        
        print(f"   Auth status: {r.status_code}")
        
        if r.status_code == 200:
            user_info = r.json()
            print("   ✅ Authentication successful")
            print(f"   User: {user_info.get('displayName', 'Unknown')}")
            print(f"   Account ID: {user_info.get('accountId', 'Unknown')}")
            print(f"   Email: {user_info.get('emailAddress', 'Unknown')}")
        elif r.status_code == 401:
            print("   ❌ Authentication failed (401)")
            print("   Check your JIRA_USER and JIRA_TOKEN")
        elif r.status_code == 403:
            print("   ❌ Authentication forbidden (403)")
            print("   Account may not have API access")
        else:
            print(f"   ❌ Auth test failed: {r.status_code}")
            print(f"   Response: {r.text[:200]}")
            
    except Exception as e:
        print(f"   ❌ Auth test error: {e}")
        return False
    
    # Test 3: Try to list projects with different methods
    print(f"\n🔍 Test 3: Project access test")
    
    endpoints_to_try = [
        "/rest/api/3/project",
        "/rest/api/2/project", 
        "/rest/api/3/project/search"
    ]
    
    for endpoint in endpoints_to_try:
        try:
            print(f"   Trying: {endpoint}")
            r = requests.get(f"{base_url}{endpoint}", 
                           auth=(JIRA_USER, JIRA_TOKEN), 
                           timeout=30)
            
            print(f"   Status: {r.status_code}")
            
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list):
                    projects = data
                else:
                    projects = data.get('values', data.get('projects', []))
                
                print(f"   ✅ Found {len(projects)} projects")
                
                if projects:
                    print("   Sample projects:")
                    for project in projects[:3]:
                        if isinstance(project, dict):
                            key = project.get('key', 'Unknown')
                            name = project.get('name', 'Unknown')
                            print(f"     - {key}: {name}")
                    return True
                else:
                    print("   ⚠️  No projects returned")
            else:
                print(f"   ❌ Failed: {r.status_code}")
                
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    # Test 4: Try a simple search
    print(f"\n🔍 Test 4: Search capability test")
    try:
        simple_jql = "ORDER BY created DESC"
        params = {"jql": simple_jql, "maxResults": 5}
        
        for endpoint in ["/rest/api/3/search", "/rest/api/2/search"]:
            print(f"   Trying search: {endpoint}")
            r = requests.get(f"{base_url}{endpoint}", 
                           auth=(JIRA_USER, JIRA_TOKEN), 
                           params=params,
                           timeout=30)
            
            print(f"   Status: {r.status_code}")
            
            if r.status_code == 200:
                data = r.json()
                issues = data.get('issues', [])
                print(f"   ✅ Search works - found {len(issues)} issues")
                
                if issues:
                    print("   Recent issues:")
                    for issue in issues[:3]:
                        key = issue.get('key', 'Unknown')
                        summary = issue.get('fields', {}).get('summary', 'No summary')
                        print(f"     - {key}: {summary[:50]}...")
                return True
            else:
                print(f"   ❌ Search failed: {r.status_code}")
                
    except Exception as e:
        print(f"   ❌ Search error: {e}")
    
    return False

def provide_recommendations():
    """Provide troubleshooting recommendations"""
    print(f"\n" + "=" * 60)
    print("RECOMMENDATIONS")
    print("=" * 60)
    
    print("Based on the test results, here are some things to check:")
    print()
    print("1. 🔐 Verify your credentials:")
    print("   - JIRA_USER should be your email address")
    print("   - JIRA_TOKEN should be an API token (not your password)")
    print("   - Create API token at: https://id.atlassian.com/manage-profile/security/api-tokens")
    print()
    print("2. 🌐 Check your Jira URL:")
    print(f"   - Current: {JIRA_BASE}")
    print("   - Should be: https://your-domain.atlassian.net")
    print("   - Make sure it doesn't have extra paths or parameters")
    print()
    print("3. 🔑 Verify permissions:")
    print("   - Your account needs 'Browse Projects' permission")
    print("   - API access must be enabled for your account")
    print("   - Contact your Jira admin if needed")
    print()
    print("4. 🔧 Test manually:")
    print("   - Try logging into the Jira web interface")
    print("   - Verify you can see projects and issues")
    print("   - Test API token with curl:")
    print(f"     curl -u {JIRA_USER}:YOUR_TOKEN {JIRA_BASE}/rest/api/3/myself")

if __name__ == "__main__":
    success = test_jira_connection()
    
    if not success:
        provide_recommendations()
    else:
        print(f"\n✅ Jira connection is working! You can now use the epic processing tools.")