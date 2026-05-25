def get_epic_link_field_id() -> str:
	"""
	Fetch the custom field ID for Epic Link from Jira Cloud.
	Returns the field ID string (e.g., 'customfield_10008') or raises if not found.
	"""
	url = f"{JIRA_BASE}/rest/api/3/field"
	r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), timeout=30)
	r.raise_for_status()
	fields = r.json()
	for field in fields:
		if field.get("name", "").lower() == "epic link":
			return field["id"]
	raise RuntimeError("Could not find Epic Link field ID in Jira.")

import os
import re
import json
import sqlite3
import sys
import argparse
import base64
import glob
from typing import List, Dict, Optional
from dotenv import load_dotenv
import requests
import pandas as pd
from datetime import datetime
import time

load_dotenv()


# ---------- Config ----------
JIRA_BASE = os.getenv("JIRA_BASE")
print("********************************************JIRA_BASE:", JIRA_BASE)

JIRA_USER = os.getenv("JIRA_USER")
JIRA_TOKEN = os.getenv("JIRA_TOKEN")
ZEPHYR_BASE = os.getenv("ZEPHYR_BASE")
ZEPHYR_USER = os.getenv("ZEPHYR_USER")
ZEPHYR_PASS = os.getenv("ZEPHYR_PASS")
ZEPHYR_TEST_FOLDER_ID = os.getenv("ZEPHYR_TEST_FOLDER_ID", "")
ZEPHYR_RELEASE_ID = os.getenv("ZEPHYR_RELEASE_ID", "")
OUT_DIR = os.getenv("OUT_DIR", "./output")
SQLITE_DB = os.getenv("SQLITE_DB", "./zephyr_mapping.db")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
SAMPLE_RESPONSE_FILE = os.getenv("SAMPLE_ZEPHYR_RESPONSE_FILE")  # optional

os.makedirs(OUT_DIR, exist_ok=True)

# minimal validation for required envs for draft mode (jira required)
if not JIRA_BASE or not JIRA_USER or not JIRA_TOKEN:
	print("Please set JIRA_BASE, JIRA_USER, JIRA_TOKEN in environment/.env. Exiting.")
	sys.exit(1)

# ---------- SQLite mapping for idempotency ----------
def init_db():
	conn = sqlite3.connect(SQLITE_DB)
	cur = conn.cursor()
	cur.execute("""
	CREATE TABLE IF NOT EXISTS mapping (
		jira_key TEXT PRIMARY KEY,
		zephyr_id TEXT,
		title TEXT,
		created_at TEXT
	)
	""")
	conn.commit()
	return conn

# ---------- Jira helpers ----------
# ---------- New Jira helpers: robust epic -> issues (Agile API + fallback) ----------
def jira_get_issues_for_epic(epic_key: str) -> List[Dict]:
    """
    Enhanced epic issue fetching that handles both classic and next-gen (team-managed) projects.
    
    For next-gen projects:
    - Uses parent-child relationship instead of Epic Link
    - Falls back to multiple JQL strategies
    
    For classic projects:
    - Uses Agile API first
    - Falls back to Epic Link field searches
    """
    issues = []
    
    # 1) Try next-gen approach first: parent-child relationship
    print(f"Attempting to find issues linked to epic {epic_key}...")
    try:
        # For next-gen projects, child issues have parent = epic_key
        jql_nextgen = f'parent = "{epic_key}"'
        print(f"  Trying next-gen JQL: {jql_nextgen}")
        
        batch = jira_search_jql(jql_nextgen)
        if batch:
            print(f"  ✅ Found {len(batch)} issues using next-gen parent relationship")
            issues.extend(batch)
            return issues
        else:
            print(f"  ⚪ Next-gen JQL returned 0 results")
    except Exception as e:
        print(f"  ❌ Next-gen approach failed: {e}")

    # 2) Try Agile API (for classic projects)
    base_url = JIRA_BASE.rstrip('/')
    agile_url = f"{base_url}/rest/agile/1.0/epic/{epic_key}/issue"
    try:
        print(f"  Trying Agile API: {agile_url}")
        start_at = 0
        while True:
            params = {"startAt": start_at, "maxResults": 50, "fields": "summary,description,labels,issuetype"}
            r = requests.get(agile_url, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
            if r.status_code == 200:
                jr = r.json()
                if jr is None:
                    print(f"  ⚠️  Agile API returned None response")
                    break
                batch = jr.get("issues", [])
                issues.extend(batch)
                if jr.get("isLast", False) or start_at + jr.get("maxResults", 0) >= jr.get("total", 0):
                    break
                start_at += jr.get("maxResults", 50)
                continue
            else:
                print(f"  Agile API returned {r.status_code}: {r.text[:100]}")
                break
    except Exception as e:
        print(f"  Agile API failed: {e}")

    # If Agile returned results, return them
    if issues:
        print(f"  ✅ Found {len(issues)} issues using Agile API")
        return issues

    # 3) Try multiple JQL fallback strategies
    print("  Trying multiple JQL fallback strategies...")
    jql_candidates = [
        # Next-gen variations
        f'project = {epic_key.split("-")[0]} AND parent = "{epic_key}"',
        f'"Parent Link" = "{epic_key}"',
        
        # Classic project variations
        f'"Epic Link" = "{epic_key}"',
        f'cf[Epic Link] = "{epic_key}"',
        f'"customfield_10002" = "{epic_key}"',  # Common Epic Link field
        f'"customfield_10008" = "{epic_key}"',  # Another common Epic Link field
        f'"customfield_10014" = "{epic_key}"',  # Another variant
        
        # Advanced searches
        f'issue in issuesInEpics("{epic_key}")',
        f'issue in issuesInEpics({epic_key})',
        f'"Epic Link" ~ "{epic_key}"',
        
        # Project-specific searches
        f'project = {epic_key.split("-")[0]} AND "Epic Link" = "{epic_key}"',
        f'project = {epic_key.split("-")[0]} AND text ~ "{epic_key}"'
    ]
    
    for i, jql in enumerate(jql_candidates, 1):
        try:
            print(f"    {i:2d}. Trying: {jql}")
            
            # Use the updated jira_search_jql function that handles endpoint changes
            batch = jira_search_jql(jql)
            if batch:
                print(f"    ✅ Found {len(batch)} issues using JQL #{i}")
                issues.extend(batch)
                break
            else:
                print(f"    ⚪ JQL #{i} returned 0 results")
                
        except Exception as je:
            print(f"    ❌ JQL #{i} failed: {je}")

    # 4) If still no results, try to get the epic itself and check if it's actually a story
    if not issues:
        print("  No child issues found. Checking if epic itself should be processed...")
        try:
            epic_issue = jira_get_issue(epic_key)
            issue_type = epic_issue.get('fields', {}).get('issuetype', {}).get('name', '').lower()
            
            if issue_type in ['story', 'task', 'bug', 'user story']:
                print(f"  ✅ '{epic_key}' is actually a {issue_type}, treating as single issue")
                return [epic_issue]
            else:
                print(f"  ℹ️  '{epic_key}' is a {issue_type} with no child issues")
                
        except Exception as e:
            print(f"  ❌ Could not fetch epic details: {e}")

    if issues:
        print(f"✅ Total found: {len(issues)} issues for epic {epic_key}")
    else:
        print(f"⚠️  No issues found for epic {epic_key}")
        print(f"   This could mean:")
        print(f"   - Epic has no linked stories yet")
        print(f"   - Epic is in a next-gen project with different structure")
        print(f"   - Epic key is incorrect")
        print(f"   - Permission issues")

    return issues

def jira_get_issue(issue_key: str) -> Dict:
	# Ensure JIRA_BASE doesn't end with slash to avoid double slashes
	base_url = JIRA_BASE.rstrip('/')
	url = f"{base_url}/rest/api/3/issue/{issue_key}"
	params = {"fields": "summary,description,labels,issuetype"}
	r = requests.get(url, auth=(JIRA_USER, JIRA_TOKEN), params=params, timeout=30)
	r.raise_for_status()
	json_response = r.json()
	if json_response is None:
		raise RuntimeError(f"Jira API returned None response for issue {issue_key}")
	return json_response

def jira_search_jql(jql: str) -> List[Dict]:
	# Try the new JQL-specific endpoint first
	# Ensure JIRA_BASE doesn't end with slash to avoid double slashes
	base_url = JIRA_BASE.rstrip('/')
	endpoints_to_try = [
		f"{base_url}/rest/api/3/search/jql",
		f"{base_url}/rest/api/3/search"
	]
	
	params = {"jql": jql, "maxResults": 500, "fields": "summary,description,labels,issuetype,parent"}
	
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
		except requests.exceptions.RequestException:
			continue  # Try next endpoint
	
	# If all endpoints fail, raise the last response
	r.raise_for_status()
	return []

# ---------- Sample Zephyr response analyzer ----------
COMMON_ID_KEYS = ["id","testcaseId","testCaseId","testcaseid","testCaseID","testcaseID","tcId","test_id"]
def analyze_sample_response(file_path: str) -> Optional[str]:
	"""
	Inspect a sample Zephyr create response JSON and return the best key name to extract created testcase id.
	Returns key path as dot-separated if nested (e.g., response.id) or None if not found.
	"""
	try:
		with open(file_path, "r", encoding="utf-8") as fh:
			j = json.load(fh)
	except Exception as e:
		print("Could not read sample response file:", e)
		return None

	# scan top-level and one-level-nested dicts for common id keys
	for k in COMMON_ID_KEYS:
		if isinstance(j, dict) and k in j:
			print(f"Found ID key '{k}' at top level in sample response.")
			return k
	# try nested under single child
	if isinstance(j, dict):
		for topk, val in j.items():
			if isinstance(val, dict):
				for k in COMMON_ID_KEYS:
					if k in val:
						print(f"Found ID key '{k}' under '{topk}' in sample response.")
						return f"{topk}.{k}"
	print("No common ID key found in sample response.")
	return None

def extract_id_from_response(resp_json: Dict, extracted_key_hint: Optional[str]) -> Optional[str]:
	"""
	Extract ID using the hint (e.g., "response.id" or "id"). If hint is None, try heuristics.
	"""
	if not isinstance(resp_json, dict):
		return None
	if extracted_key_hint:
		parts = extracted_key_hint.split(".")
		cur = resp_json
		try:
			for p in parts:
				cur = cur[p]
			return str(cur)
		except Exception:
			pass
	# fallback heuristics: find first common key anywhere in dict (search recursively)
	def find_key(d, keys):
		if not isinstance(d, dict):
			return None
		for k in keys:
			if k in d:
				return d[k]
		for v in d.values():
			if isinstance(v, dict):
				fv = find_key(v, keys)
				if fv is not None:
					return fv
		return None
	found = find_key(resp_json, COMMON_ID_KEYS)
	if found is not None:
		return str(found)
	return None

# ---------- LLM integration (OpenAI-compatible REST) ----------
def call_llm_for_ac(ac_text: str, jira_key: str, jira_summary: str) -> Dict:
	if not OPENAI_API_KEY:
		raise RuntimeError("OPENAI_API_KEY not set")
	system_msg = (
		"You are a strict JSON-only extractor that converts user acceptance criteria or free-form "
		"story descriptions into structured test artifacts for QA automation. "
		"Output must be valid JSON and follow the schema exactly: "
		'{"steps": [{"step":"Given ..."}, {"step":"When ..."}, {"step":"Then ..."}], '
		'"expected":"...", "testdata": {"field":"value", ...}, "tags": ["t1","t2"], "test_type":"Positive|Negative|Edge"}'
	)
	user_msg = (
		f"JIRA Story: {jira_key} - {jira_summary}\n\n"
		"Acceptance Criteria / Description:\n"
		f"{ac_text}\n\n"
		"Rules:\n"
		" - Produce ordered steps as explicit Given/When/Then/And lines. If no Given present, create a sensible Given.\n"
		" - 'expected' must be concise (1-2 sentences).\n"
		" - 'testdata' should be a small JSON object with example values if data fields are referenced.\n"
		" - 'tags' should include important keywords from the AC.\n"
		" - 'test_type' should be 'Positive' by default unless AC suggests invalid/negative/edge behavior.\n"
		" - Output ONLY JSON that conforms to the schema.\n"
		"If AC is empty, produce a simple When/Then and a 'note' in testdata.\n\n"
		"Now produce the JSON exactly."
	)
	payload = {
		"model": OPENAI_MODEL,
		"messages": [
			{"role": "system", "content": system_msg},
			{"role": "user", "content": user_msg}
		],
		"temperature": 0.0,
		"max_tokens": 700
	}
	headers = {"Content-Type":"application/json", "Authorization": f"Bearer {OPENAI_API_KEY}"}
	resp = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload, timeout=60)
	if resp.status_code != 200:
		raise RuntimeError(f"LLM call failed: {resp.status_code} {resp.text}")
	j = resp.json()
	try:
		content = j["choices"][0]["message"]["content"]
	except Exception as e:
		raise RuntimeError("Unexpected LLM response shape: " + json.dumps(j)[:2000])
	content_clean = content.strip()
	content_clean = re.sub(r'^```json\s*', '', content_clean, flags=re.I)
	content_clean = re.sub(r'\s*```$', '', content_clean, flags=re.I)
	try:
		parsed = json.loads(content_clean)
		parsed.setdefault("steps", [])
		parsed.setdefault("expected", "")
		parsed.setdefault("testdata", {})
		parsed.setdefault("tags", [])
		parsed.setdefault("test_type", "Positive")
		return parsed
	except json.JSONDecodeError:
		m = re.search(r'(\{[\s\S]*\})', content_clean)
		if m:
			try:
				parsed = json.loads(m.group(1))
				parsed.setdefault("steps", [])
				parsed.setdefault("expected", "")
				parsed.setdefault("testdata", {})
				parsed.setdefault("tags", [])
				parsed.setdefault("test_type", "Positive")
				return parsed
			except Exception:
				pass
		raise RuntimeError("LLM returned non-JSON output. Raw start:\n" + content_clean[:1000])

# ---------- Heuristic fallback parser ----------
def extract_acceptance_criteria(description) -> str:
	"""Extract acceptance criteria from description, handling both string and ADF formats"""
	if not description:
		return ""
	
	# Handle ADF (Atlassian Document Format) - convert to string first
	if isinstance(description, dict):
		description = convert_adf_to_text(description)
	
	# Ensure we have a string
	description = str(description) if description else ""
	
	patterns = [r'(?s)Acceptance Criteria[:\-\s]*\n(.+)', r'(?s)AC[:\-\s]*\n(.+)', r'(?s)Acceptance[:\-\s]*\n(.+)']
	for p in patterns:
		m = re.search(p, description, re.I)
		if m:
			return m.group(1).strip()
	return description.strip()

def convert_adf_to_text(adf_content) -> str:
	"""Convert Atlassian Document Format (ADF) to plain text"""
	if not isinstance(adf_content, dict):
		return str(adf_content) if adf_content else ""
	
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

def heuristic_parse(ac_text: str) -> Dict:
	if not ac_text:
		return {"steps": ["When I execute the scenario described in the story", "Then expected behavior occurs"], "expected":"Expected behavior.", "testdata": {"note":"No specific data found"}, "tags":[], "test_type":"Positive"}
	lines = [ln.strip() for ln in ac_text.splitlines() if ln.strip()]
	if any(re.match(r'^(Given|When|Then|And|But)\b', ln, re.I) for ln in lines):
		steps = lines
		expected_parts = [ln for ln in lines if re.match(r'^(Then)\b', ln, re.I)]
		expected = "\n".join(expected_parts) if expected_parts else "Expected behavior as per acceptance criteria."
	else:
		bullets = []
		for ln in lines:
			ln2 = re.sub(r'^\s*[\-\*\u2022]?\s*\d*\.*\s*', '', ln)
			bullets.append(ln2)
		steps = bullets
		expected = "Expected behavior as per acceptance criteria."
	td = {}
	text = " ".join(steps)
	if re.search(r'\bemail\b', text, re.I):
		td["email"] = f"autouser+{int(datetime.utcnow().timestamp())}@example.com"
	if re.search(r'\bphone\b|\bmobile\b', text, re.I):
		td["phone"] = "9999999999"
	if not td:
		td["note"] = "No specific data found; use valid data per environment."
	test_type = "Negative" if re.search(r'\b(error|invalid|fail|not|cannot)\b', text+expected, re.I) else "Positive"
	tags = []
	return {"steps": steps, "expected": expected, "testdata": td, "tags": tags, "test_type": test_type}

# ---------- Zephyr helpers ----------
def create_zephyr_testcase_payload_from_row(row: Dict) -> Dict:
	"""
	Build payload from a CSV row (after QA edits). Expected CSV columns:
	  jira_key, title, description, testdata (JSON string), steps (JSON list or multiline), expected, type, tags (comma-separated)
	"""
	testdata = {}
	try:
		if row.get("testdata"):
			testdata = json.loads(row["testdata"])
	except Exception:
		# keep as note
		testdata = {"note": row.get("testdata","")}
	steps_raw = []
	if row.get("steps"):
		try:
			parsed = json.loads(row["steps"])
			if isinstance(parsed, list):
				steps_raw = parsed
		except Exception:
			# maybe multiline in cell
			steps_raw = [ln.strip() for ln in str(row["steps"]).splitlines() if ln.strip()]
	expected = row.get("expected","")
	tags = []
	if row.get("tags"):
		tags = [t.strip() for t in str(row["tags"]).split(",") if t.strip()]
	test_type = row.get("type") or row.get("test_type") or "Positive"
	steps_payload = []
	for s in steps_raw:
		steps_payload.append({"step": s, "data": json.dumps(testdata), "result": expected})
	payload = {
		"name": row.get("title") or row.get("jira_key"),
		"description": row.get("description","") + "\n\n[Auto-generated testdata]\n" + json.dumps(testdata, indent=2),
		"steps": steps_payload
	}
	if ZEPHYR_TEST_FOLDER_ID:
		payload["folderId"] = int(ZEPHYR_TEST_FOLDER_ID)
	if ZEPHYR_RELEASE_ID:
		payload["releaseId"] = int(ZEPHYR_RELEASE_ID)
	# include customFields if you want
	payload["customFields"] = {"test_type": test_type, "tags": tags}
	return payload

def create_zephyr_testcase(payload: Dict) -> Dict:
	"""Enhanced Zephyr test case creation with multiple authentication methods"""
	if not ZEPHYR_BASE:
		raise RuntimeError("ZEPHYR_BASE not configured in environment")
	
	url = f"{ZEPHYR_BASE}/flex/services/rest/latest/testcase"
	headers = {"Content-Type": "application/json", "Accept": "application/json"}
	
	# Authentication attempts
	auth_attempts = []
	last_response = None
	
	# Method 1: Basic Authentication (username/password)
	if ZEPHYR_USER and ZEPHYR_PASS:
		try:
			print(f"  Attempting basic auth for {payload.get('name', 'test case')}...")
			r = requests.post(url, auth=(ZEPHYR_USER, ZEPHYR_PASS), json=payload, headers=headers, timeout=60)
			last_response = r
			if r.status_code in (200, 201):
				print("  ✅ Basic auth successful")
				try:
					return r.json()
				except Exception:
					return {"raw_text": r.text}
			auth_attempts.append(f"Basic auth failed: {r.status_code}")
		except Exception as e:
			auth_attempts.append(f"Basic auth error: {str(e)}")
	
	# Method 2: API Token Authentication
	api_token = os.getenv("ZEPHYR_API_TOKEN")
	if api_token:
		try:
			print("  Attempting API token auth...")
			token_headers = {**headers, "Authorization": f"Bearer {api_token}"}
			r = requests.post(url, json=payload, headers=token_headers, timeout=60)
			last_response = r
			if r.status_code in (200, 201):
				print("  ✅ API token auth successful")
				try:
					return r.json()
				except Exception:
					return {"raw_text": r.text}
			auth_attempts.append(f"Token auth failed: {r.status_code}")
		except Exception as e:
			auth_attempts.append(f"Token auth error: {str(e)}")
	
	# Method 3: Alternative header-based authentication
	if ZEPHYR_USER and ZEPHYR_PASS:
		try:
			print("  Attempting header-based auth...")
			import base64
			credentials = base64.b64encode(f"{ZEPHYR_USER}:{ZEPHYR_PASS}".encode()).decode()
			header_auth_headers = {**headers, "Authorization": f"Basic {credentials}"}
			r = requests.post(url, json=payload, headers=header_auth_headers, timeout=60)
			last_response = r
			if r.status_code in (200, 201):
				print("  ✅ Header-based auth successful")
				try:
					return r.json()
				except Exception:
					return {"raw_text": r.text}
			auth_attempts.append(f"Header auth failed: {r.status_code}")
		except Exception as e:
			auth_attempts.append(f"Header auth error: {str(e)}")
	
	# If all methods failed, provide detailed error information
	error_msg = f"All authentication methods failed. Attempts: {'; '.join(auth_attempts)}"
	if last_response:
		error_msg += f". Last response ({last_response.status_code}): {last_response.text}"
	
	raise RuntimeError(f"Zephyr create failed: {error_msg}")

# ---------- Utilities ----------
def safe_filename(s: str) -> str:
	return re.sub(r'[^A-Za-z0-9_\-\.]', '_', s)[:120]

# ---------- Orchestration: Draft generation ----------
def generate_draft_for_epic(epic_key: str, sample_response_hint: Optional[str]):
	conn = init_db()
	cur = conn.cursor()


	epic = jira_get_issue(epic_key)
	epic_summary = epic['fields'].get('summary','')
	print(f"Processing Epic {epic_key}: {epic_summary}")

	# Try parent field first
	try:
		jql = f'parent = "{epic_key}"'
		#stories = jira_search_jql(jql)
		stories = jira_get_issues_for_epic(epic_key)
		print(f"Found {len(stories)} stories for epic {epic_key} using parent field.")
	except requests.exceptions.HTTPError as e:
		print(f"JQL with parent field failed: {e}. Trying Epic Link custom field.")
		# Try Epic Link custom field
		try:
			epic_link_field_id = get_epic_link_field_id()
			jql = f'"{epic_link_field_id}" = "{epic_key}"'
			#stories = jira_search_jql(jql)
			stories = jira_get_issues_for_epic(epic_key)
			print(f"Found {len(stories)} stories for epic {epic_key} using Epic Link field {epic_link_field_id}.")
		except Exception as e2:
			print(f"Both parent and Epic Link JQL failed: {e2}")
			stories = []

	rows = []
	for story in stories:
		# Skip None entries (defensive check)
		if story is None:
			print("  ⚠️  Skipping None story entry")
			continue
		
		# Ensure story has required structure
		if 'key' not in story or 'fields' not in story:
			print(f"  ⚠️  Skipping malformed story entry: {story}")
			continue
			
		s_key = story['key']
		s_summary = story['fields'].get('summary','')
		s_desc = story['fields'].get('description','') or ''
		s_labels = story['fields'].get('labels', []) or []
		print(f"- Story {s_key}: {s_summary}")

		# idempotency check: skip stories already created in Zephyr (but still include in draft with note)
		cur.execute("SELECT zephyr_id FROM mapping WHERE jira_key = ?", (s_key,))
		existing = cur.fetchone()
		already_created_id = existing[0] if existing else ""

		ac_text = extract_acceptance_criteria(s_desc)
		parsed = None
		if OPENAI_API_KEY and ac_text.strip():
			try:
				parsed = call_llm_for_ac(ac_text, s_key, s_summary)
			except Exception as e:
				print("  LLM parse failed, falling back to heuristic. Error:", e)
				parsed = heuristic_parse(ac_text)
		else:
			parsed = heuristic_parse(ac_text)

		if not parsed.get("testdata"):
			parsed["testdata"] = {"note":"No specific data found; add real values during review."}
		tags = s_labels + (parsed.get("tags") or [])

		# Prepare a row for draft CSV; steps as JSON array
		rows.append({
			"jira_key": s_key,
			"title": f"{s_key} - {s_summary}",
			"description": f"Auto-generated from JIRA {s_key}\n\nOriginal description:\n{s_desc}",
			"testdata": json.dumps(parsed.get("testdata", {})),
			"steps": json.dumps(parsed.get("steps", [])),
			"expected": parsed.get("expected",""),
			"type": parsed.get("test_type","Positive"),
			"tags": ",".join(tags),
			"zephyr_id_if_exists": already_created_id
		})

	ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
	draft_filename = os.path.join(OUT_DIR, f"draft_{epic_key}_{ts}.csv")
	pd.DataFrame(rows).to_csv(draft_filename, index=False)
	print(f"Draft CSV written: {draft_filename}")
	print("Next: review/edit the CSV, then run the script with 'apply path/to/edited.csv' to create testcases in Zephyr.")
	conn.close()
	return draft_filename

# ---------- Orchestration: Apply draft and create in Zephyr ----------
def apply_draft_csv(draft_csv: str, sample_response_hint: Optional[str]):
	if not os.path.exists(draft_csv):
		print("Draft CSV not found:", draft_csv)
		return
	conn = init_db()
	cur = conn.cursor()
	df = pd.read_csv(draft_csv, dtype=str).fillna("")
	created_rows = []
	for idx, row in df.iterrows():
		jira_key = row.get("jira_key") or ""
		title = row.get("title") or jira_key
		zephyr_existing = None
		cur.execute("SELECT zephyr_id FROM mapping WHERE jira_key = ?", (jira_key,))
		r = cur.fetchone()
		if r:
			zephyr_existing = r[0]
			print(f"Skipping {jira_key} - mapping exists -> Zephyr {zephyr_existing}")
			created_rows.append({"jira_key": jira_key, "title": title, "zephyr_id": zephyr_existing, "status":"skipped"})
			continue

		payload = create_zephyr_testcase_payload_from_row(row)
		try:
			resp = create_zephyr_testcase(payload)
			# extract id
			z_id = extract_id_from_response(resp, sample_response_hint)
			if not z_id:
				# fallback synthetic id and store raw response
				z_id = f"Z_UNKNOWN_{int(datetime.utcnow().timestamp())}"
				outp = os.path.join(OUT_DIR, f"zephyr_raw_response_{jira_key}_{z_id}.json")
				with open(outp, "w", encoding="utf-8") as fh:
					json.dump(resp, fh, indent=2)
				print(f"Warning: could not extract id for {jira_key}; saved raw response to {outp}")

			# persist mapping
			cur.execute("INSERT INTO mapping (jira_key, zephyr_id, title, created_at) VALUES (?, ?, ?, ?)",
						(jira_key, str(z_id), title, datetime.utcnow().isoformat()))
			conn.commit()
			print(f"Created Zephyr TC {z_id} for {jira_key}")
			created_rows.append({"jira_key": jira_key, "title": title, "zephyr_id": z_id, "status":"created"})
		except Exception as e:
			print(f"Error creating Zephyr testcase for {jira_key}: {e}")
			created_rows.append({"jira_key": jira_key, "title": title, "zephyr_id": None, "status": f"error: {e}"})

	# write apply report
	ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
	report_file = os.path.join(OUT_DIR, f"apply_report_{safe_filename(os.path.basename(draft_csv))}_{ts}.csv")
	pd.DataFrame(created_rows).to_csv(report_file, index=False)
	print(f"Apply report written: {report_file}")
	conn.close()
	return report_file

# ---------- Enhanced Epic Processing ----------
def process_epic_with_llm(epic_key: str, sample_response_hint: Optional[str]):
	"""Process epic using LLM-based test case generation"""
	try:
		from zephyr_testcase_generator import ZephyrTestCaseGenerator
		
		print(f"Processing epic {epic_key} with enhanced LLM-based test case generation...")
		
		# Display configuration
		hybrid_enabled = os.getenv("ENABLE_HYBRID_COVERAGE", "true").lower() == "true"
		ai_weight = float(os.getenv("HYBRID_AI_WEIGHT", "0.3"))
		
		print(f"📊 Coverage Analysis Mode: {'Hybrid AI+Formula' if hybrid_enabled else 'Formula-Only'}")
		if hybrid_enabled:
			print(f"   🔧 AI Weight: {ai_weight*100:.0f}% | Formula Weight: {(1-ai_weight)*100:.0f}%")
		
		# Generate test cases using the new method
		generator = ZephyrTestCaseGenerator()
		result = generator.process_epic_to_test_cases(epic_key)
		
		test_cases = result['test_cases']
		report = result['report']
		
		print(f"\n✅ Generated {len(test_cases)} test cases from epic {epic_key}")
		print(f"   - Epic: {report['epic_title']}")
		print(f"   - User stories processed: {report['user_stories_processed']}")
		
		# Find the generated CSV file
		import glob
		csv_pattern = os.path.join(OUT_DIR, f"test_cases_{epic_key.replace('-', '_')}_*.csv")
		csv_files = glob.glob(csv_pattern)
		
		if csv_files:
			latest_csv = max(csv_files, key=os.path.getctime)
			print(f"\n📄 CSV file ready for Zephyr upload: {latest_csv}")
			print(f"   You can now run: python {sys.argv[0]} apply {latest_csv}")
			return latest_csv
		else:
			print("Warning: CSV file not found after generation")
			return None
			
	except ImportError:
		print("❌ Enhanced test case generator not available. Please ensure zephyr_testcase_generator.py is in the same directory.")
		print("   Falling back to standard draft generation...")
		return generate_draft_for_epic(epic_key, sample_response_hint)
	except Exception as e:
		print(f"❌ Error in enhanced epic processing: {e}")
		print("   Falling back to standard draft generation...")
		return generate_draft_for_epic(epic_key, sample_response_hint)

# ---------- CLI ----------
def main():
	parser = argparse.ArgumentParser(description="Zephyr Epic -> draft testcases -> apply to Zephyr")
	sub = parser.add_subparsers(dest="cmd", required=True)
	
	p_draft = sub.add_parser("draft", help="Generate draft CSV for an Epic (no Zephyr calls)")
	p_draft.add_argument("epic_key", help="Epic key (e.g., PROJ-123)")
	p_draft.add_argument("--sample-response", help="Optional: sample zephyr create-response JSON file to extract ID key", default=SAMPLE_RESPONSE_FILE)
	
	p_epic = sub.add_parser("epic", help="Enhanced: Extract epic/stories and generate comprehensive test cases using LLM")
	p_epic.add_argument("epic_key", help="Epic key (e.g., PROJ-123)")
	p_epic.add_argument("--sample-response", help="Optional: sample zephyr create-response JSON file to extract ID key", default=SAMPLE_RESPONSE_FILE)
	
	p_apply = sub.add_parser("apply", help="Apply an edited draft CSV to create testcases in Zephyr")
	p_apply.add_argument("draft_csv", help="Path to edited draft CSV (from 'draft' step)")
	p_apply.add_argument("--sample-response", help="Optional: sample zephyr create-response JSON file to extract ID key", default=SAMPLE_RESPONSE_FILE)

	args = parser.parse_args()

	# analyze sample response if provided
	sample_hint = None
	if getattr(args, "sample_response", None):
		sample_hint = analyze_sample_response(args.sample_response)

	if args.cmd == "draft":
		generate_draft_for_epic(args.epic_key, sample_hint)
	elif args.cmd == "epic":
		process_epic_with_llm(args.epic_key, sample_hint)
	elif args.cmd == "apply":
		# check Zephyr creds are set
		if not ZEPHYR_BASE or not ZEPHYR_USER or not ZEPHYR_PASS:
			print("Zephyr credentials not set in environment. Set ZEPHYR_BASE, ZEPHYR_USER, ZEPHYR_PASS and retry.")
			sys.exit(1)
		apply_draft_csv(args.draft_csv, sample_hint)

if __name__ == "__main__":
	main()
