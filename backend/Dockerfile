FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENVIRONMENT=production \
    HOST=0.0.0.0 \
    PORT=8000 \
    OCR_ENABLE_HPI=true \
    OCR_ENABLE_MKLDNN=false \
    OCR_CPU_THREADS=4 \
    OCR_REC_BATCH_SIZE=8 \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
    PADDLE_PDX_CACHE_HOME=/home/user/.cache/paddlex

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    libsm6 \
    libxext6 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt \
    && (paddleocr install_hpi_deps cpu || true)

COPY app ./app
COPY data ./data

RUN mkdir -p "$PADDLE_PDX_CACHE_HOME" && chown -R user:user /app /home/user

USER user

# İlk istekte model indirme gecikmesi olmaması için Türkçe modelleri derleme sırasında önbelleğe al.
RUN python -c "from app.ocr.engine import PaddleOcrEngine; PaddleOcrEngine(lang='tr', enable_hpi=True, cpu_threads=4)._get_client()"

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
