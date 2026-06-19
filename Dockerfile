# HOA Simplified — FastAPI one-pager web app (Hugging Face Spaces, Docker SDK)
FROM python:3.11-slim

WORKDIR /app

# Runtime deps only (no gradio/weasyprint needed by the web app)
RUN pip install --no-cache-dir \
    "fastapi>=0.110" \
    "uvicorn[standard]>=0.27" \
    "psycopg[binary]>=3.1" \
    "huggingface_hub>=0.25,<1.0" \
    "Jinja2>=3.1" \
    "python-dotenv>=1.0"

COPY web ./web
COPY generator ./generator

EXPOSE 7860
CMD ["uvicorn", "web.main:app", "--host", "0.0.0.0", "--port", "7860"]
