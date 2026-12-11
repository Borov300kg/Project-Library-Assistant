FROM python:3.11-slim


LABEL maintainer="Kramervlad" \
      description="Личная библиотека — десктопное приложение на Python (Tkinter + SQLite)" \
      version="1.0.0"
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DISPLAY=:0
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3-tk \
        libx11-6 \
        libxext6 \
        x11-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY main.py .
COPY tests.py .

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

ENV BOOKS_DB=/app/data/books.db


CMD ["python", "main.py"]
