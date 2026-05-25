# Quick Start: Launch the Web App

Follow these simple steps to run the interactive web application:

## 1. Install Web Dependencies
```bash
pip install streamlit pillow plotly
```

Or install everything:
```bash
pip install -r requirements.txt
```

## 2. Launch the Application
```bash
streamlit run app.py
```

The app will automatically open in your browser at: **http://localhost:8501**

## 3. Use the Application

### Basic Workflow:
1. **Enter Epic Key** (e.g., `CS-1`) in the sidebar
2. **Upload Images** (optional) - Click "Browse files" and select PNG/JPG files
3. **Configure Options** (optional) - Expand "Advanced Options" if needed
4. **Click "Generate Test Cases"** button
5. **View Results** in the tabs:
   - 📋 Test Cases - Filterable table view
   - 📊 Coverage Report - Visual metrics and charts
   - 📈 Statistics - Generation stats
   - 📄 HTML Report - Interactive coverage report
   - 💾 Downloads - Export files

## Features at a Glance

### 🎯 Key Features:
- **Drag & Drop Images**: Upload UI screenshots for better test generation
- **Interactive Tables**: Filter by type, priority, source
- **Real-time Metrics**: Live coverage statistics
- **Visual Charts**: Bar charts and graphs
- **Detailed Views**: Click any test case to see full details
- **Multiple Exports**: Download CSV, JSON, HTML, Excel

### 🚀 Benefits:
- No command-line needed
- Beautiful, modern interface
- Real-time feedback
- Easy to share results
- Professional reports

## Troubleshooting

### Port Already in Use?
```bash
streamlit run app.py --server.port 8888
```

### Can't Access from Browser?
The URL is usually: `http://localhost:8501`

If the browser doesn't open automatically:
1. Look for the URL in the terminal
2. Copy and paste it into your browser

### Need Help?
See the full guide: [WEB_APP_GUIDE.md](WEB_APP_GUIDE.md)

---

**That's it! Start generating test cases with a beautiful UI! 🎉**
