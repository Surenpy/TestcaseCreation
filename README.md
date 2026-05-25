# Zephyr PoC Agent

A Python CLI tool to convert JIRA Epic/Story acceptance criteria into Zephyr test cases, with LLM-powered parsing (optional), draft/review CSV workflow, and adaptive Zephyr ID extraction.

## Features
- LLM-powered AC->test artifact conversion (optional; set OPENAI_API_KEY)
- Draft & review step: generates a draft CSV for QA review
- Apply-draft mode: reads an edited draft CSV and creates testcases in Zephyr
- Adaptive Zephyr ID extraction using a sample response JSON file

## Usage
1. Install dependencies:
   ```sh
   pip install -r requirements.txt
   ```
2. Copy `.env.sample` to `.env` and fill in required values.
3. Generate draft CSV for an Epic:
   ```sh
   python zephyr_agent_epic_to_tc_reviewable.py draft EPIC-KEY
   ```
4. QA edits the generated draft CSV in `output/`
5. Apply/create from edited draft:
   ```sh
   python zephyr_agent_epic_to_tc_reviewable.py apply path/to/edited_draft.csv
   ```

See `.env.sample` for required environment variables.
