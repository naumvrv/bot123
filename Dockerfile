# Crypto Signal Bot Dockerfile
FROM python:3.11-slim

# Метаданные
LABEL maintainer="Vlad"
LABEL description="Crypto Trading Signal Bot with ML"

# Переменные окружения
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Рабочая директория
WORKDIR /app

# Системные зависимости
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Копируем зависимости
COPY pyproject.toml ./
COPY README.md ./

# Устанавливаем зависимости
RUN pip install --upgrade pip setuptools wheel && \
    pip install .

# Копируем код
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./

# Создаём директории
RUN mkdir -p /app/models /app/logs /app/data

# Непривилегированный пользователь
RUN useradd -m -u 1000 botuser && \
    chown -R botuser:botuser /app
USER botuser

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/metrics || exit 1

# Порт для метрик
EXPOSE 8000

# Запуск
CMD ["python", "-m", "src.app.main"]





