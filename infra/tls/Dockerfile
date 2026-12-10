FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openssl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/secureshop
COPY init.py .
CMD ["python", "init.py"]
