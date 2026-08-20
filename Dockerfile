FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev \
    tesseract-ocr tesseract-ocr-hin tesseract-ocr-script-deva \
    && rm -rf /var/lib/apt/lists/*

# Platform deps first (cached layer), then CPU-only PyTorch, then ML libs.
# Avoids ~8GB CUDA wheels in the API/worker image.
COPY requirements-api.txt requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements-ml.txt

COPY . .

COPY backend/docker/api-entrypoint.sh /app/entrypoint.sh
COPY backend/docker/db-init.sh /app/db-init.sh
RUN chmod +x /app/entrypoint.sh /app/db-init.sh

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["/app/entrypoint.sh"]
