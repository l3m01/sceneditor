FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    SCENEDITOR_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE NOTICE ./
COPY sceneditor ./sceneditor
COPY web ./web

RUN pip install ".[gpu]"

VOLUME ["/models", "/data"]
EXPOSE 8765

# There is no login. Publish this port through an SSH tunnel or the host's
# private proxy, or stop the pod as soon as you are done testing.
CMD ["sceneditor", "--host", "0.0.0.0", "--no-browser", "--port", "8765"]
