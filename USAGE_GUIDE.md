# Epic to Test Case Generation - Usage Guide

This comprehensive solution extracts user story information from Jira epics and generates detailed test cases in Zephyr Enterprise format using AI-powered analysis.

## Features

### 🔍 Epic & User Story Extraction
- **Epic Information**: Title, description, acceptance criteria, labels
- **User Story Information**: Title, description, acceptance criteria, story points, priority
- **Smart Parsing**: Handles Gherkin format (Given/When/Then) and bullet-point acceptance criteria
- **Atlassian Document Format (ADF)**: Automatically converts ADF to plain text

### 🤖 AI-Powered Test Case Generation
- **LLM Integration**: Uses OpenAI GPT models for intelligent test case creation
- **Template Fallback**: Works without AI for basic test case generation
- **Comprehensive Coverage**: Generates positive, negative, boundary, and edge case tests
- **Zephyr Format**: Output is ready for Zephyr Enterprise import

### 📁 Multi-Format Output
- **CSV Format**: Ready for direct Zephyr import
- **JSON Format**: Detailed structured view
- **Generation Reports**: Track what was processed and created

## Installation & Setup

### 1. Environment Configuration

Create or update your `.env` file with the following configuration:

```env
# Jira Configuration (Required)
JIRA_BASE=https://your-domain.atlassian.net
JIRA_USER=your-email@company.com
JIRA_TOKEN=your-jira-api-token

# Zephyr Configuration (Required for uploading)
ZEPHYR_BASE=https://your-zephyr-instance.com
ZEPHYR_USER=your-zephyr-username
ZEPHYR_PASS=your-zephyr-password
ZEPHYR_TEST_FOLDER_ID=123
ZEPHYR_RELEASE_ID=456

# OpenAI Configuration (Optional - for AI-powered generation)
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4o-mini

# Output Configuration
OUT_DIR=./output
SQLITE_DB=./zephyr_mapping.db
```

### 2. Required Python Packages

Install the required packages:

```bash
pip install -r requirements.txt
```

If `requirements.txt` doesn't exist, install manually:

```bash
pip install requests pandas python-dotenv openai
```

## Usage Methods

### Method 1: Enhanced Epic Processing (Recommended)

This method uses AI to analyze epic and user stories, then generates comprehensive test cases:

```bash
# Generate test cases from an epic using AI analysis
python zephyr_agent_epic_to_tc_reviewable.py epic PROJ-123

# Upload the generated test cases to Zephyr
python zephyr_agent_epic_to_tc_reviewable.py apply output/test_cases_PROJ_123_*.csv
```

**What this does:**
1. Extracts epic title, description, acceptance criteria
2. Finds all user stories linked to the epic
3. Extracts user story details and acceptance criteria
4. Uses AI to generate 3-5 test cases per user story
5. Creates CSV and JSON files ready for Zephyr import
6. Generates a detailed report of what was processed

### Method 2: Standard Draft Processing

This method uses the original heuristic-based approach:

```bash
# Generate draft CSV from epic
python zephyr_agent_epic_to_tc_reviewable.py draft PROJ-123

# Review and edit the generated CSV file
# Then apply to Zephyr
python zephyr_agent_epic_to_tc_reviewable.py apply output/draft_PROJ-123_*.csv
```

### Method 3: Standalone Epic Extraction

Use the extraction tool independently:

```bash
# Extract epic and user story information to JSON
python epic_story_extractor.py
# Enter epic key when prompted: PROJ-123
```

### Method 4: Standalone Test Case Generation

Use the test case generator independently:

```bash
# Generate test cases with AI analysis
python zephyr_testcase_generator.py
# Enter epic key when prompted: PROJ-123
```

## Output Files

### CSV Format (Zephyr Import Ready)
- **File**: `test_cases_EPIC_KEY_TIMESTAMP.csv`
- **Columns**: `jira_key`, `title`, `description`, `testdata`, `steps`, `expected`, `type`, `tags`, `zephyr_id_if_exists`
- **Usage**: Direct import into Zephyr Enterprise

### JSON Format (Detailed View)
- **File**: `test_cases_EPIC_KEY_TIMESTAMP.json`
- **Content**: Structured test case data with full details
- **Usage**: Review, analysis, custom processing

### Generation Report
- **File**: `generation_report_EPIC_KEY_TIMESTAMP.json`
- **Content**: Summary of processing, counts, metadata
- **Usage**: Track what was generated and verify completeness

## Test Case Structure

Each generated test case includes:

- **TC_ID**: Unique identifier (format: `TC_STORY_KEY_###`)
- **TC_Title**: Descriptive title (max 100 characters)
- **TC_Description**: Detailed description referencing source user story
- **Test_Data**: JSON format with sample test data
- **Test_Steps**: Step-by-step instructions as JSON array
- **Expected_Result**: Clear expected outcome
- **Test_Type**: "Positive" or "Negative"
- **Tags**: Relevant tags (story key, feature areas, test types)
- **Priority**: Inherited from user story priority

## Example Test Case Output

```json
{
  "tc_id": "TC_PROJ_123_001",
  "tc_title": "Verify successful user login with valid credentials",
  "tc_description": "Test case derived from PROJ-123 - User Login Feature. Validates that users can successfully login with correct credentials and access dashboard.",
  "test_data": {
    "username": "testuser@example.com",
    "password": "ValidPass123",
    "expected_redirect": "/dashboard"
  },
  "test_steps": [
    "Navigate to login page",
    "Enter valid username in username field",
    "Enter valid password in password field",
    "Click Login button",
    "Verify redirection occurs"
  ],
  "expected_result": "User is successfully authenticated and redirected to dashboard with welcome message",
  "test_type": "Positive",
  "tags": ["login", "authentication", "smoke", "proj-123"],
  "priority": "High"
}
```

## Advanced Features

### Smart Acceptance Criteria Parsing

The system intelligently parses various formats of acceptance criteria:

1. **Gherkin Format**:
   ```
   Scenario: User login
   Given I am on the login page
   When I enter valid credentials
   Then I should be redirected to dashboard
   ```

2. **Bullet Points**:
   ```
   AC1: System should validate user credentials
   AC2: Invalid login should show error message
   AC3: Successful login redirects to dashboard
   ```

3. **Numbered Lists**:
   ```
   1. User enters username and password
   2. System validates credentials
   3. User is logged in or error is shown
   ```

### AI Prompt Engineering

The system uses sophisticated prompts to ensure comprehensive test coverage:

- **Happy Path Scenarios**: Standard successful workflows
- **Error Handling**: Invalid inputs, network failures, timeouts
- **Boundary Conditions**: Minimum/maximum values, edge cases
- **Security Testing**: Input validation, authentication, authorization
- **Cross-browser/Platform**: Where applicable

### Fallback Mechanisms

- **No AI Available**: Template-based generation still works
- **Network Issues**: Graceful error handling with informative messages
- **Missing Data**: Smart defaults and placeholder generation
- **Authentication Failures**: Multiple auth method attempts

## Troubleshooting

### Common Issues

1. **Jira Authentication Failure**:
   - Verify `JIRA_BASE`, `JIRA_USER`, `JIRA_TOKEN` in `.env`
   - Test Jira access with: `curl -u user:token https://domain.atlassian.net/rest/api/3/myself`

2. **Epic Not Found**:
   - Verify epic key format (e.g., `PROJ-123`)
   - Ensure you have read access to the epic
   - Check if epic exists in Jira

3. **No User Stories Found**:
   - Verify user stories are linked to the epic
   - Check Epic Link field configuration in Jira
   - Try the Agile API access permissions

4. **AI Generation Failure**:
   - Verify `OPENAI_API_KEY` in `.env`
   - Check OpenAI API quota and billing
   - System will fall back to template generation

5. **Zephyr Upload Issues**:
   - Run the credential verifier: `python zephyr_credential_verifier.py`
   - Check Zephyr base URL and authentication method
   - Verify test folder and release IDs

### Debug Mode

Enable verbose logging by setting:

```env
DEBUG=true
```

This will provide detailed output for troubleshooting.

## Best Practices

### 1. Epic Preparation
- Ensure epics have clear descriptions and acceptance criteria
- Link user stories properly to epics
- Use consistent acceptance criteria format (preferably Gherkin)

### 2. Test Case Review
- Always review generated test cases before uploading
- Customize test data for your specific environment
- Add environment-specific tags and priorities

### 3. Iterative Process
- Start with a small epic to test the process
- Refine your acceptance criteria based on generated outputs
- Build up to larger epics once the process is working well

### 4. Team Workflow
- Use version control for generated CSV files
- Review test cases as a team before uploading
- Establish naming conventions for test case IDs

## Integration with CI/CD

You can integrate this tool into your CI/CD pipeline:

```yaml
# Example GitHub Actions workflow
name: Generate Test Cases
on:
  push:
    paths: ['epics/*.txt']

jobs:
  generate-tests:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    - name: Setup Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.9'
    - name: Install dependencies
      run: pip install -r requirements.txt
    - name: Generate test cases
      run: |
        for epic in $(cat epics/epic_list.txt); do
          python zephyr_agent_epic_to_tc_reviewable.py epic $epic
        done
    - name: Upload artifacts
      uses: actions/upload-artifact@v2
      with:
        name: test-cases
        path: output/
```

## Support & Maintenance

### File Structure
```
TestcaseCreation/
├── zephyr_agent_epic_to_tc_reviewable.py  # Main script
├── epic_story_extractor.py                # Epic/story extraction
├── zephyr_testcase_generator.py           # AI test case generation
├── zephyr_credential_verifier.py          # Authentication helper
├── .env                                   # Configuration
├── requirements.txt                       # Dependencies
├── output/                                # Generated files
└── README.md                             # This guide
```

### Version History
- **v1.0**: Basic epic to draft CSV generation
- **v2.0**: Enhanced AI-powered test case generation
- **v2.1**: Improved authentication and error handling
- **v2.2**: Multi-format acceptance criteria parsing

For issues and feature requests, please contact the development team or create an issue in the project repository.
