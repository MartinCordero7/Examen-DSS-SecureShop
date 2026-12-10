FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
USER 10001:10001
EXPOSE 8001
CMD ["uvicorn", "app.main:application", "--factory", "--host", "0.0.0.0", "--port", "8001", "--no-access-log", "--no-proxy-headers"]
