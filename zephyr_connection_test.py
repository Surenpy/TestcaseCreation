"""
Zephyr Connection Diagnostic Tool
Tests various authentication methods and provides detailed feedback
"""
import os
import requests
import json
from dotenv import load_dotenv
from typing import Dict, List, Tuple

load_dotenv()

class ZephyrConnectionTester:
    def __init__(self):
        self.base_url = os.getenv("ZEPHYR_BASE")
        self.username = os.getenv("ZEPHYR_USER")
        self.password = os.getenv("ZEPHYR_PASS")
        self.api_token = os.getenv("ZEPHYR_API_TOKEN")  # Alternative token
        
    def print_config(self):
        """Display current configuration (masking sensitive data)"""
        print("=" * 60)
        print("ZEPHYR CONNECTION CONFIGURATION")
        print("=" * 60)
        print(f"Base URL: {self.base_url}")
        print(f"Username: {self.username}")
        print(f"Password: {'*' * len(self.password) if self.password else 'NOT SET'}")
        print(f"API Token: {'*' * 10 if self.api_token else 'NOT SET'}")
        print("=" * 60)
        
    def test_basic_auth(self) -> Tuple[bool, Dict]:
        """Test basic authentication"""
        if not all([self.base_url, self.username, self.password]):
            return False, {"error": "Missing basic auth credentials"}
            
        try:
            url = f"{self.base_url}/flex/services/rest/latest/project"
            response = requests.get(
                url, 
                auth=(self.username, self.password), 
                timeout=30,
                headers={"Accept": "application/json"}
            )
            
            return response.status_code == 200, {
                "status_code": response.status_code,
                "response": response.text[:500] if response.text else "No response body",
                "headers": dict(response.headers)
            }
        except Exception as e:
            return False, {"error": str(e)}
    
    def test_token_auth(self) -> Tuple[bool, Dict]:
        """Test token-based authentication"""
        if not all([self.base_url, self.api_token]):
            return False, {"error": "Missing token credentials"}
            
        try:
            url = f"{self.base_url}/flex/services/rest/latest/project"
            headers = {
                "Authorization": f"Bearer {self.api_token}",
                "Accept": "application/json",
                "Content-Type": "application/json"
            }
            
            response = requests.get(url, headers=headers, timeout=30)
            
            return response.status_code == 200, {
                "status_code": response.status_code,
                "response": response.text[:500] if response.text else "No response body",
                "headers": dict(response.headers)
            }
        except Exception as e:
            return False, {"error": str(e)}
    
    def test_connection_only(self) -> Tuple[bool, Dict]:
        """Test if the base URL is reachable"""
        if not self.base_url:
            return False, {"error": "Base URL not configured"}
            
        try:
            # Test basic connectivity without auth
            response = requests.get(
                f"{self.base_url}/flex/services/rest/latest/healthcheck",
                timeout=10
            )
            
            return True, {
                "status_code": response.status_code,
                "reachable": True,
                "response": response.text[:200] if response.text else "No response body"
            }
        except requests.exceptions.RequestException:
            # Try alternative endpoint
            try:
                response = requests.get(f"{self.base_url}", timeout=10)
                return True, {
                    "status_code": response.status_code,
                    "reachable": True,
                    "response": "Base URL is reachable"
                }
            except Exception as e:
                return False, {"error": str(e), "reachable": False}
        except Exception as e:
            return False, {"error": str(e), "reachable": False}
    
    def run_all_tests(self):
        """Run comprehensive connection tests"""
        self.print_config()
        
        tests = [
            ("Connection Test", self.test_connection_only),
            ("Basic Authentication", self.test_basic_auth),
            ("Token Authentication", self.test_token_auth)
        ]
        
        results = []
        for test_name, test_func in tests:
            print(f"\n🔍 Testing: {test_name}")
            print("-" * 40)
            
            success, details = test_func()
            results.append((test_name, success, details))
            
            if success:
                print(f"✅ {test_name}: SUCCESS")
                if "status_code" in details:
                    print(f"   Status Code: {details['status_code']}")
                if "response" in details and len(details["response"]) < 200:
                    print(f"   Response: {details['response']}")
            else:
                print(f"❌ {test_name}: FAILED")
                print(f"   Error: {details.get('error', 'Unknown error')}")
                if "status_code" in details:
                    print(f"   Status Code: {details['status_code']}")
                if "response" in details:
                    print(f"   Response: {details['response']}")
        
        self.print_recommendations(results)
        return results
    
    def print_recommendations(self, results: List):
        """Provide recommendations based on test results"""
        print("\n" + "=" * 60)
        print("RECOMMENDATIONS")
        print("=" * 60)
        
        connection_success = results[0][1] if results else False
        basic_auth_success = results[1][1] if len(results) > 1 else False
        token_auth_success = results[2][1] if len(results) > 2 else False
        
        if not connection_success:
            print("🔧 1. Check your ZEPHYR_BASE URL in .env file")
            print("   - Ensure the URL is correct and accessible")
            print("   - Try accessing the URL in a browser")
            print("   - Contact your Zephyr administrator for the correct URL")
            
        elif not basic_auth_success and not token_auth_success:
            print("🔧 1. Verify your Zephyr credentials:")
            print("   - Check ZEPHYR_USER and ZEPHYR_PASS in .env")
            print("   - Contact your Zephyr administrator")
            print("   - Try logging into Zephyr web interface with same credentials")
            print("\n🔧 2. Consider alternative authentication:")
            print("   - Some Zephyr instances require API tokens")
            print("   - Set ZEPHYR_API_TOKEN in .env if available")
            print("   - Check if your organization uses SSO or other auth methods")
            
        elif basic_auth_success:
            print("✅ Basic authentication is working!")
            print("   You can proceed with test case creation.")
            
        elif token_auth_success:
            print("✅ Token authentication is working!")
            print("   Update your script to use token authentication.")
        
        print("\n📋 Next Steps:")
        print("1. Update your .env file with correct credentials")
        print("2. Run: python zephyr_agent_epic_to_tc_reviewable.py apply output\\sample_zephyr_test_data.csv")
        print("3. If issues persist, contact your Zephyr administrator")

def main():
    print("Zephyr Connection Diagnostic Tool")
    print("This tool will help identify authentication issues with your Zephyr instance.\n")
    
    tester = ZephyrConnectionTester()
    tester.run_all_tests()

if __name__ == "__main__":
    main()
