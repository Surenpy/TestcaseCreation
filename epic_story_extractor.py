"""
Epic and User Story Extraction Module
Extracts structured information from Jira epics and user stories for test case generation
"""

import os
import re
import json
import requests
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

# Configuration
JIRA_BASE = os.getenv("JIRA_BASE")
JIRA_USER = os.getenv("JIRA_USER") 
JIRA_TOKEN = os.getenv("JIRA_TOKEN")

@dataclass
class AcceptanceCriteria:
    """Structure for acceptance criteria"""
    scenario: str
    given: List[str]
    when: List[str]
    then: List[str]
    raw_text: str

@dataclass
class UserStory:
    """Structure for user story information"""
    key: str
    title: str
    description: str
    acceptance_criteria: List[AcceptanceCriteria]
    labels: List[str]
    story_points: Optional[int]
    priority: str
    issue_type: str

@dataclass
class Epic:
    """Structure for epic information"""
    key: str
    title: str
    description: str
    acceptance_criteria: List[AcceptanceCriteria]
    labels: List[str]
    user_stories: List[UserStory]

class EpicStoryExtractor:
    """Extract structured information from Jira epics and user stories"""
    
    def __init__(self):
        if not all([JIRA_BASE, JIRA_USER, JIRA_TOKEN]):
            raise ValueError("Missing Jira configuration. Check JIRA_BASE, JIRA_USER, JIRA_TOKEN in .env")
    
    def get_epic_link_field_id(self) -> str:
        """
        Fetch the custom field ID for Epic Link from Jira Cloud.
        Note: This may not exist in next-gen projects which use parent-child relationships instead.
        """
        try:
            base_url = JIRA_BASE.rstrip('/')
            url = f"{base_url}/rest/api/3/field"
            r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), timeout=30)
            r.raise_for_status()
            fields = r.json()
            
            # Look for Epic Link field variations
            epic_link_candidates = []
            for field in fields:
                field_name = field.get('name', '').lower()
                field_id = field.get('id', '')
                
                # Direct matches
                if field_name in ['epic link', 'epic-link', 'epiclink']:
                    return field_id
                
                # Partial matches
                if 'epic' in field_name and 'link' in field_name:
                    epic_link_candidates.append((field_id, field_name))
                
                # Custom field with epic in the name
                if field_id.startswith('customfield_') and 'epic' in field_name:
                    epic_link_candidates.append((field_id, field_name))
            
            # Return the first candidate if any found
            if epic_link_candidates:
                field_id, field_name = epic_link_candidates[0]
                print(f"Found potential Epic Link field: {field_name} ({field_id})")
                return field_id
            
            # Common default Epic Link field IDs to try
            common_epic_fields = ['customfield_10002', 'customfield_10008', 'customfield_10014']
            print(f"No Epic Link field found by name, trying common field IDs: {common_epic_fields}")
            return common_epic_fields[0]  # Return first common one to try
            
        except Exception as e:
            print(f"Could not fetch Epic Link field ID: {e}")
            # Return a common default
            return 'customfield_10002'
    
    def extract_acceptance_criteria(self, description: str) -> List[AcceptanceCriteria]:
        """
        Extract acceptance criteria from description text.
        Supports multiple formats: Gherkin, bullet points, numbered lists
        """
        if not description:
            return []
        
        criteria_list = []
        
        # Pattern 1: Gherkin format (Given/When/Then)
        gherkin_pattern = r'(?:Scenario|AC\s*\d*):?\s*(.+?)(?=(?:Scenario|AC\s*\d*|$))'
        gherkin_matches = re.findall(gherkin_pattern, description, re.IGNORECASE | re.DOTALL)
        
        for match in gherkin_matches:
            scenario_text = match.strip()
            
            # Extract Given/When/Then statements
            given_statements = re.findall(r'Given\s+(.+?)(?=When|Then|$)', scenario_text, re.IGNORECASE | re.DOTALL)
            when_statements = re.findall(r'When\s+(.+?)(?=Then|Given|$)', scenario_text, re.IGNORECASE | re.DOTALL)
            then_statements = re.findall(r'Then\s+(.+?)(?=Given|When|$)', scenario_text, re.IGNORECASE | re.DOTALL)
            
            # Clean up statements
            given = [stmt.strip() for stmt in given_statements]
            when = [stmt.strip() for stmt in when_statements]
            then = [stmt.strip() for stmt in then_statements]
            
            # Extract scenario name
            scenario_name_match = re.match(r'^(.+?)(?:Given|When|Then)', scenario_text, re.IGNORECASE)
            scenario_name = scenario_name_match.group(1).strip() if scenario_name_match else "Unnamed Scenario"
            
            if given or when or then:
                criteria_list.append(AcceptanceCriteria(
                    scenario=scenario_name,
                    given=given,
                    when=when,
                    then=then,
                    raw_text=scenario_text
                ))
        
        # Pattern 2: Bullet points or numbered acceptance criteria
        if not criteria_list:
            bullet_patterns = [
                r'(?:AC\s*\d*|Acceptance\s+Criteria?)\s*:?\s*(.+?)(?=(?:AC\s*\d*|Acceptance\s+Criteria?|$))',
                r'(?:•|\*|-|\d+\.)\s*(.+?)(?=(?:•|\*|-|\d+\.)|$)',
            ]
            
            for pattern in bullet_patterns:
                matches = re.findall(pattern, description, re.IGNORECASE | re.DOTALL)
                for i, match in enumerate(matches):
                    criteria_text = match.strip()
                    if len(criteria_text) > 10:  # Filter out very short matches
                        criteria_list.append(AcceptanceCriteria(
                            scenario=f"Acceptance Criteria {i+1}",
                            given=[],
                            when=[],
                            then=[criteria_text],
                            raw_text=criteria_text
                        ))
                
                if criteria_list:
                    break
        
        return criteria_list
    
    def get_epic_details(self, epic_key: str) -> Epic:
        """Extract detailed information from an epic"""
        base_url = JIRA_BASE.rstrip('/')
        url = f"{base_url}/rest/api/3/issue/{epic_key}"
        params = {
            "fields": "summary,description,labels,components,fixVersions,priority,status,customfield_10011"  # Include epic name field
        }
        
        r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
        r.raise_for_status()
        epic_data = r.json()
        
        fields = epic_data.get('fields', {})
        
        # Extract epic information
        title = fields.get('summary', '')
        description = fields.get('description', '')
        if isinstance(description, dict):  # ADF format
            description = self._extract_text_from_adf(description)
        
        labels = fields.get('labels', [])
        acceptance_criteria = self.extract_acceptance_criteria(description)
        
        # Get user stories in this epic
        user_stories = self.get_user_stories_for_epic(epic_key)
        
        return Epic(
            key=epic_key,
            title=title,
            description=description,
            acceptance_criteria=acceptance_criteria,
            labels=labels,
            user_stories=user_stories
        )
    
    def get_user_stories_for_epic(self, epic_key: str) -> List[UserStory]:
        """Get all user stories associated with an epic (handles both classic and next-gen projects)"""
        user_stories = []
        
        print(f"Searching for user stories linked to epic {epic_key}...")
        
        # Method 1: Next-gen projects (parent-child relationship)
        try:
            print("  Trying next-gen parent-child relationship...")
            jql_nextgen = f'parent = "{epic_key}"'
            
            issues = self.jira_search_jql(jql_nextgen)
            if issues:
                print(f"  ✅ Found {len(issues)} issues using next-gen approach")
                for issue in issues:
                    # Skip None entries (defensive check)
                    if issue is None:
                        print("  ⚠️  Skipping None issue entry")
                        continue
                    user_story = self._extract_user_story_from_issue(issue)
                    if user_story:
                        user_stories.append(user_story)
                return user_stories
            else:
                print("  ⚪ No issues found with next-gen approach")
                
        except Exception as e:
            import traceback
            print(f"  ❌ Next-gen approach failed: {e}")
            print(f"  Traceback: {traceback.format_exc()}")
        
        # Method 2: Try Agile API (classic projects)
        try:
            print("  Trying Agile API...")
            base_url = JIRA_BASE.rstrip('/')
            agile_url = f"{base_url}/rest/agile/1.0/epic/{epic_key}/issue"
            r = requests.get(agile_url, auth=(JIRA_USER, JIRA_TOKEN), timeout=30)
            if r.status_code == 200:
                issues_data = r.json()
                if issues_data is None:
                    print("  ⚠️  Agile API returned None response")
                    raise Exception("Agile API returned None response")
                issues = issues_data.get('issues', [])
                
                if issues:
                    print(f"  ✅ Found {len(issues)} issues using Agile API")
                    for issue in issues:
                        # Skip None entries (defensive check)
                        if issue is None:
                            print("  ⚠️  Skipping None issue entry")
                            continue
                        user_story = self._extract_user_story_from_issue(issue)
                        if user_story:
                            user_stories.append(user_story)
                    return user_stories
                else:
                    print("  ⚪ No issues found with Agile API")
            else:
                print(f"  ❌ Agile API returned {r.status_code}: {r.text[:100]}")
        except Exception as e:
            print(f"  ❌ Agile API failed: {e}")
        
        # Method 3: Multiple JQL fallback strategies
        print("  Trying multiple JQL fallback strategies...")
        jql_strategies = [
            # Next-gen variations
            f'project = {epic_key.split("-")[0]} AND parent = "{epic_key}"',
            f'"Parent Link" = "{epic_key}"',
            
            # Classic Epic Link approaches
            f'"Epic Link" = "{epic_key}"',
            f'cf[Epic Link] = "{epic_key}"',
            
            # Try to find Epic Link field dynamically
            None,  # Placeholder for dynamic Epic Link field discovery
            
            # Advanced searches
            f'issue in issuesInEpics("{epic_key}")',
            f'project = {epic_key.split("-")[0]} AND "Epic Link" = "{epic_key}"',
        ]
        
        for i, jql in enumerate(jql_strategies, 1):
            if jql is None:
                # Dynamic Epic Link field discovery
                try:
                    print(f"    {i}. Trying dynamic Epic Link field discovery...")
                    epic_link_field_id = self.get_epic_link_field_id()
                    jql = f'"{epic_link_field_id}" = "{epic_key}"'
                except Exception as e:
                    print(f"    {i}. Epic Link field discovery failed: {e}")
                    continue
            
            try:
                print(f"    {i}. Trying JQL: {jql}")
                issues = self.jira_search_jql(jql)
                if issues:
                    print(f"    ✅ Found {len(issues)} issues using JQL #{i}")
                    for issue in issues:
                        # Skip None entries (defensive check)
                        if issue is None:
                            print("    ⚠️  Skipping None issue entry")
                            continue
                        user_story = self._extract_user_story_from_issue(issue)
                        if user_story:
                            user_stories.append(user_story)
                    return user_stories
                else:
                    print(f"    ⚪ JQL #{i} returned 0 results")
            except Exception as e:
                print(f"    ❌ JQL #{i} failed: {e}")
        
        # Method 4: Check if the epic itself is actually a story
        if not user_stories:
            print("  No child issues found. Checking if epic is actually a story...")
            try:
                base_url = JIRA_BASE.rstrip('/')
                url = f"{base_url}/rest/api/3/issue/{epic_key}"
                params = {"fields": "summary,description,labels,issuetype,priority,customfield_10016"}
                r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
                
                if r.status_code == 200:
                    epic_issue = r.json()
                    issue_type = epic_issue.get('fields', {}).get('issuetype', {}).get('name', '').lower()
                    
                    if issue_type in ['story', 'task', 'bug', 'user story']:
                        print(f"  ✅ '{epic_key}' is actually a {issue_type}, treating as single story")
                        user_story = self._extract_user_story_from_issue(epic_issue)
                        if user_story:
                            user_stories.append(user_story)
                    else:
                        print(f"  ℹ️  '{epic_key}' is a {issue_type} with no child issues")
                        
            except Exception as e:
                print(f"  ❌ Could not check epic details: {e}")
        
        if user_stories:
            print(f"✅ Total found: {len(user_stories)} user stories for epic {epic_key}")
        else:
            print(f"⚠️  No user stories found for epic {epic_key}")
            print("   Possible reasons:")
            print("   - Epic has no linked stories")
            print("   - Different project structure (next-gen vs classic)")
            print("   - Permission issues")
            print("   - Epic key is incorrect")
        
        return user_stories
    
    def jira_search_jql(self, jql: str) -> List[Dict]:
        """Execute JQL search with fallback for different API endpoints"""
        # Try the new JQL-specific endpoint first, then fallback to regular search
        base_url = JIRA_BASE.rstrip('/')
        endpoints_to_try = [
            f"{base_url}/rest/api/3/search/jql",
            f"{base_url}/rest/api/3/search"
        ]
        
        params = {
            "jql": jql,
            "maxResults": 500,
            "fields": "summary,description,labels,issuetype,priority,customfield_10016,parent"  # Include story points and parent
        }
        
        for endpoint in endpoints_to_try:
            try:
                r = requests.get(endpoint, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
                if r.status_code == 200:
                    json_response = r.json()
                    if json_response is None:
                        print(f"Warning: Endpoint {endpoint} returned None response")
                        continue
                    return json_response.get("issues", [])
                elif r.status_code == 410:
                    continue  # Try next endpoint
                else:
                    r.raise_for_status()
            except requests.exceptions.RequestException as e:
                if "410" in str(e):
                    continue  # Try next endpoint
                raise
        
        # If all endpoints fail, raise the last response
        r.raise_for_status()
        return []
    
    def _extract_user_story_from_issue(self, issue_data: Dict) -> Optional[UserStory]:
        """Extract user story information from Jira issue data"""
        # Defensive check for None issue_data
        if issue_data is None:
            return None
        
        fields = issue_data.get('fields', {})
        
        # Only process user stories, tasks, bugs (not epics)
        issue_type = fields.get('issuetype', {}).get('name', '').lower()
        if issue_type in ['epic']:
            return None
        
        key = issue_data.get('key', '')
        title = fields.get('summary', '')
        description = fields.get('description', '')
        
        # Handle ADF format description
        if isinstance(description, dict):
            description = self._extract_text_from_adf(description)
        
        labels = fields.get('labels', [])
        story_points = fields.get('customfield_10016')  # Common story points field
        priority_obj = fields.get('priority') or {}
        priority = priority_obj.get('name', 'Medium') if isinstance(priority_obj, dict) else 'Medium'
        
        # Extract acceptance criteria from description
        acceptance_criteria = self.extract_acceptance_criteria(description)
        
        return UserStory(
            key=key,
            title=title,
            description=description,
            acceptance_criteria=acceptance_criteria,
            labels=labels,
            story_points=story_points,
            priority=priority,
            issue_type=issue_type
        )
    
    def _extract_text_from_adf(self, adf_content: Dict) -> str:
        """Extract plain text from Atlassian Document Format (ADF)"""
        if not isinstance(adf_content, dict):
            return str(adf_content)
        
        def extract_text_recursive(node):
            text_parts = []
            
            if isinstance(node, dict):
                # Handle text nodes
                if node.get('type') == 'text':
                    text_parts.append(node.get('text', ''))
                
                # Handle other content
                if 'content' in node:
                    for child in node['content']:
                        text_parts.append(extract_text_recursive(child))
                
                # Add line breaks for certain node types
                if node.get('type') in ['paragraph', 'heading']:
                    text_parts.append('\n')
            
            elif isinstance(node, list):
                for item in node:
                    text_parts.append(extract_text_recursive(item))
            
            return ''.join(text_parts)
        
        return extract_text_recursive(adf_content).strip()
    
    def extract_epic_and_stories(self, epic_key: str) -> Dict:
        """Main method to extract all epic and user story information"""
        print(f"Extracting information for epic: {epic_key}")
        
        epic = self.get_epic_details(epic_key)
        
        # Prepare structured output
        result = {
            "epic": {
                "key": epic.key,
                "title": epic.title,
                "description": epic.description,
                "acceptance_criteria": [
                    {
                        "scenario": ac.scenario,
                        "given": ac.given,
                        "when": ac.when,
                        "then": ac.then,
                        "raw_text": ac.raw_text
                    } for ac in epic.acceptance_criteria
                ],
                "labels": epic.labels
            },
            "user_stories": [
                {
                    "key": story.key,
                    "title": story.title,
                    "description": story.description,
                    "acceptance_criteria": [
                        {
                            "scenario": ac.scenario,
                            "given": ac.given,
                            "when": ac.when,
                            "then": ac.then,
                            "raw_text": ac.raw_text
                        } for ac in story.acceptance_criteria
                    ],
                    "labels": story.labels,
                    "story_points": story.story_points,
                    "priority": story.priority,
                    "issue_type": story.issue_type
                } for story in epic.user_stories
            ]
        }
        
        print(f"Extracted epic with {len(epic.user_stories)} user stories")
        return result

# Example usage
if __name__ == "__main__":
    extractor = EpicStoryExtractor()
    
    # Test with a sample epic key
    epic_key = input("Enter epic key (e.g., PROJ-123): ").strip()
    if epic_key:
        try:
            result = extractor.extract_epic_and_stories(epic_key)
            
            # Save to JSON file
            output_file = f"epic_extraction_{epic_key.replace('-', '_')}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            
            print(f"Epic and user story information saved to: {output_file}")
            
        except Exception as e:
            print(f"Error extracting epic information: {e}")
