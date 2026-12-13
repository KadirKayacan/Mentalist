FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY mentalist ./mentalist

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 mentalist

ENV PYTHONDONTWRITEBYTECODE=1
USER mentalist

ENTRYPOINT ["mentalist"]
CMD ["--help"]
