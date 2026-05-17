FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install deps first to keep the layer cached when only source changes.
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY src ./src
COPY config ./config

# Create unprivileged runtime user.
RUN useradd --create-home --uid 1000 northstar && \
    chown -R northstar:northstar /app
USER northstar

EXPOSE 8000

# Production: uvicorn with multiple workers. Override the command for one-off scripts.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
