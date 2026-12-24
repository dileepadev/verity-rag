# The API image (docs/design.md §17.6): CPU-only PyTorch, no Docling, no model weights.
# The two local models are downloaded when the container starts. DISABLE_SAFETENSORS_CONVERSION
# stops transformers from downloading bge-m3 (2.3 GB) a second time in another format.
FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=0 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_NO_DEFAULT_GROUPS=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --group embed --no-install-project \
    && rm -rf .venv/lib/python3.12/site-packages/torch/test .venv/lib/python3.12/site-packages/torch/include
COPY README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --group embed

FROM python:3.12-slim-bookworm
RUN useradd --create-home --uid 10001 app && mkdir /models && chown app /models
WORKDIR /app
COPY --from=build /app /app
COPY configs ./configs
USER app
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/models \
    HF_HUB_DISABLE_TELEMETRY=1 \
    DISABLE_SAFETENSORS_CONVERSION=1 \
    HOST=0.0.0.0 \
    LOG_FORMAT=json
EXPOSE 8000
CMD ["python", "-m", "verity_rag.api"]
