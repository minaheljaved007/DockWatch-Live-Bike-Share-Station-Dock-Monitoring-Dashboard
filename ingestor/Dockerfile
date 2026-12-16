FROM python:3.13.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Supercronic v0.2.52 and verify official GitHub release SHA256 checksum
RUN set -eux; \
    arch="$(dpkg --print-architecture)"; \
    case "$arch" in \
        amd64) \
            bin="supercronic-linux-amd64"; \
            sha256="e618162b8c48b42027460defcfebf68349011c99c65e263a9965623a035be48f"; \
            ;; \
        arm64) \
            bin="supercronic-linux-arm64"; \
            sha256="24b5a952bd025cb4d49f900b9c68e3d7c525e155296b08457cb9bc6514be2a1d"; \
            ;; \
        *) \
            echo "Unsupported architecture: $arch" >&2; \
            exit 1; \
            ;; \
    esac; \
    curl -fsSLO "https://github.com/aptible/supercronic/releases/download/v0.2.52/${bin}"; \
    echo "${sha256}  ${bin}" | sha256sum -c -; \
    chmod +x "${bin}"; \
    mv "${bin}" /usr/local/bin/supercronic

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY crontab ./crontab

CMD ["sh", "-c", "python -m app.main || echo 'Initial ingest run failed; continuing to supercronic'; exec supercronic /app/crontab"]
