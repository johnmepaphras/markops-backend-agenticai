# Use Python 3.11 slim image
FROM python:3.11-slim

# RUN apt-get update && apt-get install -y --no-install-recommends supervisor && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_SYSTEM_PYTHON=1

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies using uv
RUN uv sync --frozen --no-dev

# Copy application code
COPY . .

# Copy supervisor configuration
# COPY supervisord.conf /etc/supervisord.conf

# Expose ports (API + Flower)
# EXPOSE 3050 5555
EXPOSE 3080

# Run supervisord
# CMD ["uv", "run", "supervisord", "-c", "/etc/supervisord.conf"]
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3080"]
