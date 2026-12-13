# syntax=docker/dockerfile:1
# One image for the Streamlit app, the MCP server and the ingest job.
# Target "dev" adds pytest + ruff.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

# libglib: needed by opencv-headless; curl: healthcheck + tessdata download.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Vietnamese OCR model (tesserocr wheels bundle Tesseract itself). Baked into the
# image so a fresh clone on EC2 works without scripts/setup_ocr.sh.
RUN mkdir -p /opt/tessdata \
    && curl -fsSL --retry 3 -o /opt/tessdata/vie.traineddata \
       https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata
ENV TESSDATA_DIR=/opt/tessdata

# Install dependencies first so code edits do not invalidate this layer.
COPY pyproject.toml ./
RUN mkdir -p src && touch src/__init__.py \
    && pip install . && pip uninstall -y tro-ly-van-ban-phap-luat \
    && rm -rf src build *.egg-info

# tiktoken downloads its encodings on first use: bake them in so containers count tokens
# offline (D-027). cl100k_base = embeddings, o200k_base = gpt-5* chat models.
ENV TIKTOKEN_CACHE_DIR=/opt/tiktoken
RUN python -c "import tiktoken; [tiktoken.get_encoding(e) for e in ('cl100k_base', 'o200k_base')]" \
    && chmod -R a+rX /opt/tiktoken

COPY src ./src
COPY app ./app
COPY mcp_server ./mcp_server
COPY scripts ./scripts
COPY .streamlit ./.streamlit

RUN mkdir -p data/raw .cache out && chmod -R a+rwX data .cache out

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fs http://localhost:8501/_stcore/health || exit 1
CMD ["streamlit", "run", "app/streamlit_app.py"]

FROM base AS dev
RUN pip install "pytest>=8" "ruff>=0.6" "import-linter>=2.1"
COPY pyproject.toml ./
COPY tests ./tests
