FROM python:3.12-slim

WORKDIR /app

# System deps:
#   libpq-dev gcc    - psycopg2 build
#   poppler-utils    - pdfplumber PDF rendering
#   tesseract + bul  - OCR for scanned PDFs
#   openjdk-17-jre-headless + wget - mpxj CLI for .mpp parsing
RUN apt-get update && apt-get install -y \
    libpq-dev gcc \
    poppler-utils \
    tesseract-ocr tesseract-ocr-bul \
    openjdk-21-jre-headless \
    wget \
    unzip \
    && rm -rf /var/lib/apt/lists/*

# Download mpxj distribution zip (.mpp → JSON conversion, MS Project support)
RUN mkdir -p /opt/mpxj && \
    wget -q -O /tmp/mpxj.zip \
      "https://github.com/joniles/mpxj/releases/download/v13.4.0/mpxj-13.4.0.zip" && \
    unzip -q /tmp/mpxj.zip "mpxj/mpxj.jar" "mpxj/lib/*" -d /tmp/mpxj_extract && \
    cp /tmp/mpxj_extract/mpxj/mpxj.jar /opt/mpxj/ && \
    cp /tmp/mpxj_extract/mpxj/lib/*.jar /opt/mpxj/ && \
    rm -rf /tmp/mpxj.zip /tmp/mpxj_extract && \
    printf '#!/bin/bash\nexec java -cp "/opt/mpxj/mpxj.jar:/opt/mpxj/*" net.sf.mpxj.sample.MpxjConvert "$@"\n' \
      > /opt/mpxj/mpxj-cli.sh && \
    chmod +x /opt/mpxj/mpxj-cli.sh

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# REDIS_URL env var is set in docker-compose; rq reads it automatically.
# Do NOT use --url ${REDIS_URL} here — JSON array form bypasses the shell,
# so ${REDIS_URL} would be passed as a literal string instead of expanded.
ENTRYPOINT ["/entrypoint.sh"]
