# Crypto Signal Bot Dockerfile (Multi-stage build)

# ==========================
# Stage 1: Builder
# ==========================
FROM python:3.11-slim AS builder

# Метаданные
LABEL maintainer="Vlad"
LABEL description="Crypto Trading Signal Bot with ML"

# Переменные окружения для builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Системные зависимости для сборки
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Копируем только зависимости для кеширования слоя
COPY pyproject.toml README.md ./

# Устанавливаем зависимости
RUN pip install --upgrade pip setuptools wheel && \
    pip install .

# ==========================
# Stage 2: Runtime
# ==========================
FROM python:3.11-slim AS runtime

# Переменные окружения
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

# Рабочая директория
WORKDIR /app

# Системные зависимости runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Копируем установленные пакеты из builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Копируем код приложения
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./

# Создаём директории
RUN mkdir -p /app/models /app/logs /app/data /app/storage

# Непривилегированный пользователь
RUN useradd -m -u 1000 botuser && \
    chown -R botuser:botuser /app
USER botuser

# Healthcheck (проверяет readiness через health endpoint)
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8080/readyz || exit 1

# Порты
EXPOSE 8000 8080
# 8000 - Prometheus metrics
# 8080 - Health checks (/healthz, /readyz)

# Запуск
CMD ["python", "-m", "src.app.main"]
