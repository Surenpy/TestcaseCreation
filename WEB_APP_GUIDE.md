# 🌐 Web Application Guide

## Overview

Interactive web application for Zephyr Test Case Generation with a beautiful, user-friendly interface.

## Features

### ✨ Core Functionality
- **Epic Input**: Simply enter your Jira epic key
- **Image Upload**: Drag & drop UI screenshots/mockups
- **Real-time Generation**: Watch progress as test cases are generated
- **Interactive Tables**: Filter, sort, and search test cases
- **Visual Coverage**: Charts and metrics for coverage analysis
- **HTML Report Viewer**: Embedded interactive coverage reports
- **Multiple Downloads**: Export in CSV, JSON, HTML, Excel formats

### 🎨 User Interface
- **Clean Design**: Modern, intuitive interface
- **Responsive Layout**: Works on desktop and tablet
- **Multiple Tabs**: Organized views for different aspects
- **Real-time Filters**: Filter test cases by type, priority, source
- **Detailed View**: Click any test case to see full details
- **Progress Indicators**: Visual feedback during generation

## Installation

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

This installs:
- `streamlit` - Web framework
- `Pillow` - Image processing
- `plotly` - Interactive charts
- All existing project dependencies

### 2. Verify Installation
```bash
streamlit --version
```

Should display: `Streamlit, version 1.28.0` (or higher)

## Running the Web App

### Basic Launch
```bash
streamlit run app.py
```

The app will automatically open in your browser at: `http://localhost:8501`

### Custom Port
```bash
streamlit run app.py --server.port 8080
```

### Network Access (for remote teams)
```bash
streamlit run app.py --server.address 0.0.0.0
```

## Using the Web App

### Step 1: Enter Epic Key
1. In the sidebar, enter your Jira epic key (e.g., `CS-1`)
2. The format is: `PROJECT-NUMBER`

### Step 2: Upload Images (Optional)
1. Click "Browse files" in the sidebar
2. Select one or more images:
   - UI screenshots
   - Wireframes
   - Design mockups
3. Preview uploaded images in the expandable section
4. Images are automatically saved with proper naming

### Step 3: Configure Options (Optional)
Expand "Advanced Options" to:
- ✅ **Enable Image Analysis**: Use AI vision for better test steps
- ✅ **Generate E2E Tests**: Create end-to-end scenarios
- ✅ **Enable Hybrid Coverage**: AI + Formula analysis
- 🎚️ **AI Weight**: Adjust AI influence (0-100%)

### Step 4: Generate Test Cases
1. Click "🚀 Generate Test Cases" button
2. Wait for generation (1-3 minutes)
3. See progress spinner with status updates

### Step 5: View Results

#### Tab 1: Test Cases 📋
- **Summary Metrics**: Total, Positive, Negative, E2E counts
- **Interactive Table**: 
  - Filter by Type, Priority, Source
  - Sort by any column
  - Search functionality
- **Detailed View**:
  - Select any test case
  - View complete details
  - See test data, steps, expected results

#### Tab 2: Coverage Report 📊
- **Coverage Metrics**: Requirements, test cases, percentages
- **Visual Charts**: Bar charts of coverage by requirement
- **Coverage Gaps**: Identified missing coverage
- **Recommendations**: AI-suggested improvements

#### Tab 3: Statistics 📈
- **Generation Summary**: Epic info, timestamp
- **Distribution Charts**: Test cases by story
- **Hybrid Analysis**: AI vs Formula scores (if enabled)

#### Tab 4: HTML Report 📄
- **Embedded Report**: Full HTML coverage report
- **Interactive**: Click, scroll, explore
- **Professional**: Ready to share with stakeholders

#### Tab 5: Downloads 💾
Download generated files:
- **Test Cases**:
  - CSV format (Zephyr-ready)
  - JSON format (detailed)
- **Coverage Reports**:
  - HTML (interactive)
  - Excel workbook (analysis)
  - Traceability matrix (CSV)

## Features in Detail

### Image Upload & Processing
```
Supported Formats: PNG, JPG, JPEG, GIF, WebP
Max Size: 200MB per image (Streamlit default)
Naming: Automatic (preserves original names)
Storage: ./images/ folder
```

**Best Practices:**
- Name images with story keys: `CS-3.png`, `CS-4_mockup.jpg`
- Upload clear, high-resolution screenshots
- Include multiple states (default, filled, error)

### Interactive Filtering
**Test Cases Table:**
- Multi-select filters for Type, Priority, Source
- Real-time filtering (instant updates)
- Preserves all data (just hides filtered rows)
- Export filtered results

### Coverage Visualization
**Charts Include:**
- Coverage percentage by requirement
- Test distribution by story
- Type distribution (Positive/Negative/E2E)
- Priority distribution

### Detailed Test Case View
**For Each Test Case:**
- Full ID and title
- Complete description
- Test data (formatted JSON)
- Step-by-step instructions
- Expected result
- Tags and metadata

## Configuration

### Environment Variables
The web app uses the same `.env` file:
```bash
# Jira Configuration
JIRA_BASE=https://yourinstance.atlassian.net
JIRA_USER=your.email@example.com
JIRA_TOKEN=your_api_token

# OpenAI Configuration
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
OPENAI_VISION_MODEL=gpt-4o

# Feature Toggles (can override in UI)
ENABLE_IMAGE_ANALYSIS=true
GENERATE_E2E_TESTS=true
ENABLE_HYBRID_COVERAGE=true
HYBRID_AI_WEIGHT=0.3
```

### Streamlit Configuration
Create `.streamlit/config.toml` for customization:
```toml
[theme]
primaryColor = "#1f77b4"
backgroundColor = "#ffffff"
secondaryBackgroundColor = "#f0f2f6"
textColor = "#262730"
font = "sans serif"

[server]
port = 8501
enableCORS = false
enableXsrfProtection = true
maxUploadSize = 200

[browser]
gatherUsageStats = false
```

## Troubleshooting

### App Won't Start
```bash
# Check if port is already in use
netstat -ano | findstr :8501

# Kill process if needed (Windows)
taskkill /PID <process_id> /F

# Try different port
streamlit run app.py --server.port 8888
```

### Images Not Uploading
- Check file size (< 200MB)
- Verify format (PNG, JPG, JPEG, GIF, WebP)
- Ensure permissions on `./images/` folder
- Check browser console for errors

### Generation Takes Too Long
- Check OpenAI API quota
- Reduce number of images
- Disable E2E generation if not needed
- Check network connection

### Reports Not Displaying
- Verify files exist in `./output/` folder
- Check file permissions
- Look for errors in terminal
- Refresh the page

## Advanced Usage

### Custom Styling
Edit the CSS in `app.py`:
```python
st.markdown("""
<style>
    /* Your custom CSS here */
</style>
""", unsafe_allow_html=True)
```

### Adding New Tabs
```python
tabs = st.tabs([
    "📋 Test Cases",
    "📊 Coverage Report",
    "🆕 Your New Tab"
])

with tabs[2]:
    st.markdown("## Your New Tab Content")
    # Your code here
```

### Custom Metrics
```python
# Add to statistics tab
with tabs[2]:
    st.metric(
        "Custom Metric",
        value=calculate_custom_metric(),
        delta="change from baseline"
    )
```

## Deployment

### Local Network Sharing
```bash
# Get your local IP
ipconfig  # Windows
ifconfig  # Mac/Linux

# Run with network access
streamlit run app.py --server.address 0.0.0.0

# Share URL with team
# http://<your-ip>:8501
```

### Cloud Deployment Options

#### Streamlit Cloud (Easiest)
1. Push code to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect repository
4. Deploy (free tier available)

#### Heroku
```bash
# Create Procfile
echo "web: streamlit run app.py --server.port $PORT --server.address 0.0.0.0" > Procfile

# Deploy
heroku create your-app-name
git push heroku main
```

#### AWS/Azure/GCP
- Use Docker container
- Deploy to cloud run/app service
- See Streamlit docs for details

## Performance Tips

### For Large Epics
- Generate test cases offline first
- Load results into web app for viewing
- Use caching for repeated views

### For Multiple Users
- Deploy to cloud platform
- Use session state for user isolation
- Consider adding authentication

### For Better UX
- Enable caching with `@st.cache_data`
- Use `st.spinner()` for long operations
- Add progress bars for multi-step processes

## Screenshots

### Main Interface
```
┌─────────────────────────────────────────────────┐
│  🧪 Zephyr Test Case Generator                  │
├─────────────────────────────────────────────────┤
│ Sidebar              │ Main Content              │
│ ├─ Epic Key         │ ├─ Welcome Screen         │
│ ├─ Upload Images    │ └─ Instructions           │
│ ├─ Advanced Options │                            │
│ └─ Generate Button  │                            │
└─────────────────────────────────────────────────┘
```

### Results View
```
┌─────────────────────────────────────────────────┐
│ Tabs: Test Cases | Coverage | Stats | HTML | DL │
├─────────────────────────────────────────────────┤
│ 📊 Metrics: Total | Positive | Negative | E2E   │
├─────────────────────────────────────────────────┤
│ 🔍 Filters: Type ▼ | Priority ▼ | Source ▼     │
├─────────────────────────────────────────────────┤
│ ID    │ Title        │ Type     │ Priority      │
│ TC_001│ Verify login │ Positive │ High          │
│ TC_002│ Invalid pass │ Negative │ Medium        │
└─────────────────────────────────────────────────┘
```

## FAQ

### Can I run this without OpenAI API?
Yes, but with limited functionality. The app will use template-based generation.

### Does it work offline?
Partially. You need internet for:
- Jira API calls
- OpenAI API calls
But can view previously generated results offline.

### Can multiple people use it?
Yes, each user gets their own session. Deploy to cloud for team access.

### Is my data secure?
- Images stored locally
- API keys in .env (not committed)
- No data sent to external services except Jira/OpenAI APIs

### Can I customize the UI?
Yes! Edit `app.py` - it's pure Python with Streamlit components.

## Support

### Issues
- Check terminal for error messages
- Review Streamlit logs
- Verify .env configuration
- Test API connections

### Resources
- [Streamlit Documentation](https://docs.streamlit.io)
- [Project README](README.md)
- [Usage Guide](USAGE_GUIDE.md)

## Future Enhancements

🔮 Planned features:
- [ ] Real-time collaboration
- [ ] Test execution tracking
- [ ] Integration with CI/CD
- [ ] Custom templates
- [ ] Bulk epic processing
- [ ] Team dashboards
- [ ] Historical analytics

## Contributing

Want to improve the web app?
1. Fork the repository
2. Make changes to `app.py`
3. Test locally
4. Submit pull request

---

**Enjoy your interactive test case generation! 🎉**
