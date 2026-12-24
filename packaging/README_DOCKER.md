# Docker

## Build

```bash
docker build -f packaging/Dockerfile -t gama-harness:latest .
```

The build uses `python:3.12-slim` and requires network access for optional Python packages (`requests`, `pymssql`). Secrets are excluded by `.dockerignore` and the build fails if secret files are detected.

## Run

```bash
docker run -d --rm -p 7198:7125 --env-file .env gama-harness:latest
```

Runtime environment variables are documented in `.env.example` and `packaging/gama-harness.env.example`. Never bake API keys or tokens into the image. Put the container behind a TLS reverse proxy or private-net Serve for remote access.
