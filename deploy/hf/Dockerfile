FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE NOTICE ./
COPY sceneditor ./sceneditor
COPY web ./web

RUN pip install ".[gpu]"

EXPOSE 7860

# Hugging Face Spaces route traffic to port 7860.
CMD ["sceneditor", "--host", "0.0.0.0", "--no-browser", "--port", "7860"]
