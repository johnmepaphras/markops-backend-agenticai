# Multi-stage build for production deployment
FROM python:3.11-slim-bookworm AS builder

# Install uv provided by Astral
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

# Install build dependencies
# RUN apt-get update && apt-get install -y \
#     gcc \
#     postgresql-client \
#     && rm -rf /var/lib/apt/lists/*

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies using uv
# --frozen ensures we respect the lockfile
# --no-dev skips development dependencies
ENV UV_COMPILE_BYTECODE=1
RUN uv sync --frozen --no-dev

# Production stage
FROM python:3.11-slim-bookworm

WORKDIR /app

# Install runtime dependencies
# RUN apt-get update && apt-get install -y \
#     postgresql-client \
#     curl \
#     && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /app/.venv /app/.venv

# Update PATH to use the virtual environment
ENV PATH="/app/.venv/bin:$PATH"

# Copy application code
COPY . .

# Create non-root user
# RUN useradd -m -u 1000 markops && \
#     chown -R markops:markops /app && \
#     mkdir -p /app/credentials && \
#     chown -R markops:markops /app/credentials

# Make sure scripts are executable
# RUN chmod +x scripts/*.sh || true

# USER markops

# Expose port
EXPOSE 3050

# Health check
# HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    # CMD curl -f http://localhost:8000/health || exit 1

# Default command
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3050"]
