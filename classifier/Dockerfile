FROM python:3.14-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Set uv environment for container use.
# UV_PROJECT_ENVIRONMENT places the venv at /venv (outside /app) so it survives
# the dev compose volume mount (./classifier:/app) without being hidden.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/venv

WORKDIR /app

# Install dependencies via uv (layer-cached before copying app code).
# The Vercel Blob SDK is only used with MODEL_STORAGE=BLOB on Vercel, so the
# image skips it (specs/classifier-model-storage-blob.md).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache \
    --no-install-package vercel-blob \
    --no-install-package vercel-headers \
    --no-install-package vercel-internal-core \
    --no-install-package vercel-oidc

# Add venv to PATH so uvicorn etc. are available system-wide
ENV PATH="/venv/bin:$PATH"

COPY app ./app
COPY data ./data

EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
