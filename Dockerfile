FROM python:3.11-slim

LABEL maintainer="Q2A with AI" \
      description="Q2A Test Case Generator — Streamlit + FastAPI"

WORKDIR /app

# System deps (for Playwright, lxml, etc.)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        curl gcc g++ libxml2-dev libxslt1-dev && \
    rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir fastapi uvicorn[standard]

# Install Playwright browsers
RUN playwright install --with-deps chromium

# Application code
COPY . .

# Default output directory
RUN mkdir -p /app/output

# Expose Streamlit + Webhook ports
EXPOSE 8501 8000

# Healthcheck on Streamlit
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8501/_stcore/health || exit 1

# Default: start Streamlit (override in docker-compose for webhook)
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
