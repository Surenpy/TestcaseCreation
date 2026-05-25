"""
Zephyr Credential Verification Tool
Interactive tool to test and verify Zephyr authentication credentials
"""
import os
import requests
import json
import base64
from dotenv import load_dotenv
import getpass

load_dotenv()

class ZephyrCredentialVerifier:
    def __init__(self):
        self.base_url = os.getenv("ZEPHYR_BASE", "")
        self.current_user = os.getenv("ZEPHYR_USER", "")
        self.current_pass = os.getenv("ZEPHYR_PASS", "")
        
    def test_credentials(self, username: str, password: str, method: str = "basic") -> dict:
        """Test specific credentials with different authentication methods"""
        if not self.base_url:
            return {"success": False, "error": "ZEPHYR_BASE not configured"}
        
        url = f"{self.base_url}/flex/services/rest/latest/project"
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        
        try:
            if method == "basic":
                response = requests.get(url, auth=(username, password), headers=headers, timeout=30)
            elif method == "header":
                credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
                headers["Authorization"] = f"Basic {credentials}"
                response = requests.get(url, headers=headers, timeout=30)
            elif method == "token":
                headers["Authorization"] = f"Bearer {password}"  # password is actually token
                response = requests.get(url, headers=headers, timeout=30)
            else:
                return {"success": False, "error": f"Unknown method: {method}"}
            
            success = response.status_code == 200
            return {
                "success": success,
                "status_code": response.status_code,
                "method": method,
                "response": response.text[:300] if response.text else "No response body",
                "projects_found": len(response.json()) if success and response.text else 0
            }
            
        except Exception as e:
            return {"success": False, "error": str(e), "method": method}
    
    def interactive_credential_test(self):
        """Interactive credential testing"""
        print("🔐 Zephyr Credential Verification Tool")
        print("=" * 50)
        print(f"Current Zephyr Base URL: {self.base_url}")
        print()
        
        if not self.base_url:
            print("❌ ZEPHYR_BASE not configured. Please update your .env file.")
            return
        
        # Test current credentials first
        if self.current_user and self.current_pass:
            print(f"🧪 Testing current credentials from .env file:")
            print(f"   Username: {self.current_user}")
            print(f"   Password: {'*' * len(self.current_pass)}")
            print()
            
            methods = [
                ("basic", "Basic Authentication"),
                ("header", "Header-based Authentication"),
                ("token", "Token Authentication")
            ]
            
            for method, description in methods:
                print(f"Testing {description}...")
                result = self.test_credentials(self.current_user, self.current_pass, method)
                if result["success"]:
                    print(f"✅ {description}: SUCCESS")
                    print(f"   Found {result.get('projects_found', 0)} projects")
                    print(f"   Update your script to use '{method}' authentication")
                    return result
                else:
                    print(f"❌ {description}: FAILED")
                    print(f"   Error: {result.get('error', 'Unknown error')}")
                    if "status_code" in result:
                        print(f"   Status: {result['status_code']}")
                print()
        
        # Interactive credential entry
        print("🔄 Current credentials failed. Let's try manual entry:")
        print()
        
        while True:
            username = input("Enter Zephyr username (or 'quit' to exit): ").strip()
            if username.lower() == 'quit':
                break
                
            password = getpass.getpass("Enter Zephyr password/token: ").strip()
            if not password:
                continue
            
            print("\nTesting authentication methods...")
            
            methods = [
                ("basic", "Basic Authentication"),
                ("header", "Header-based Authentication"), 
                ("token", "Token Authentication (treating password as token)")
            ]
            
            success_found = False
            for method, description in methods:
                print(f"  {description}...")
                result = self.test_credentials(username, password, method)
                if result["success"]:
                    print(f"  ✅ SUCCESS with {description}")
                    print(f"     Found {result.get('projects_found', 0)} projects")
                    print()
                    print("🎉 Working credentials found!")
                    print("📝 Update your .env file with:")
                    print(f"   ZEPHYR_USER={username}")
                    print(f"   ZEPHYR_PASS={password}")
                    if method == "token":
                        print("   # Note: Use token authentication method in script")
                    success_found = True
                    break
                else:
                    print(f"  ❌ Failed: {result.get('error', 'Unknown error')}")
            
            if success_found:
                break
            else:
                print("\n❌ All authentication methods failed with these credentials.")
                retry = input("Try different credentials? (y/n): ").strip().lower()
                if retry != 'y':
                    break
        
        print("\n📞 If no credentials work, contact your Zephyr administrator for:")
        print("   1. Correct authentication method (basic auth, API tokens, SSO)")
        print("   2. API access permissions")
        print("   3. Correct base URL")
    
    def verify_and_update_env(self):
        """Verify credentials and optionally update .env file"""
        result = self.interactive_credential_test()
        
        if result and result.get("success"):
            update = input("\nUpdate .env file with working credentials? (y/n): ").strip().lower()
            if update == 'y':
                self.update_env_file(result)
    
    def update_env_file(self, result: dict):
        """Update .env file with working credentials"""
        try:
            # Read current .env
            env_path = ".env"
            if os.path.exists(env_path):
                with open(env_path, 'r') as f:
                    lines = f.readlines()
            else:
                lines = []
            
            # Update relevant lines
            updated_lines = []
            found_user = False
            found_pass = False
            
            for line in lines:
                if line.startswith("ZEPHYR_USER="):
                    updated_lines.append(f"ZEPHYR_USER={self.current_user}\n")
                    found_user = True
                elif line.startswith("ZEPHYR_PASS="):
                    updated_lines.append(f"ZEPHYR_PASS={self.current_pass}\n")
                    found_pass = True
                else:
                    updated_lines.append(line)
            
            # Add missing entries
            if not found_user:
                updated_lines.append(f"ZEPHYR_USER={self.current_user}\n")
            if not found_pass:
                updated_lines.append(f"ZEPHYR_PASS={self.current_pass}\n")
            
            # Write back to file
            with open(env_path, 'w') as f:
                f.writelines(updated_lines)
            
            print(f"✅ Updated {env_path} with working credentials")
            
        except Exception as e:
            print(f"❌ Error updating .env file: {e}")

def main():
    verifier = ZephyrCredentialVerifier()
    verifier.interactive_credential_test()

if __name__ == "__main__":
    main()
