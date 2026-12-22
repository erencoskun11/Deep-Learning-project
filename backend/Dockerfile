FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PROJE_KOK=/app PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements-api.txt .
RUN pip install -r requirements-api.txt
RUN pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
RUN pip install keras==3.10.0
ENV KERAS_BACKEND=torch

COPY backend ./backend
COPY src ./src

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:uygulama", "--host", "0.0.0.0", "--port", "8000"]
