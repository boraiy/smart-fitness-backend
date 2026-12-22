# Smart Fitness Backend — free-tier friendly (single worker, lazy models)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    MEDIAPIPE_DISABLE_GPU=1 \
    TEMP_VIDEO_DIR=/tmp/temp_videos \
    PORT=8000

# OpenCV/MediaPipe runtime libraries only (no desktop/audio stack)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libgles2 libglib2.0-0 libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-server.txt ./
RUN pip install --no-cache-dir -r requirements-server.txt

# Only what the server needs at runtime. models_rec/, the duplicated
# "RecommentionsystemOfthe gym/" tree, docs and tests stay out of the image.
COPY app ./app
COPY data/__init__.py data/synthetic_training_generator.py data/model_feature_importance.csv ./data/
COPY exercice_data ./exercice_data
COPY nutration_data ./nutration_data
COPY models ./models

RUN mkdir -p /tmp/temp_videos && useradd --create-home appuser \
    && chown -R appuser:appuser /app /tmp/temp_videos
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/health" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --ws-max-size 4194304"]
