# syntax=docker/dockerfile:1.4
# Auto-Fix System - Slim Image with Lazy Model Loading
# This creates a ~2GB base image with Ollama + Python + dependencies
# Models are pulled on first use (lazy loading) to keep image size small

FROM nvidia/cuda:12.1.0-base-ubuntu22.04

# Prevent interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive

# Install system dependencies with BuildKit cache
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y \
    curl \
    git \
    bash \
    python3.11 \
    python3.11-venv \
    python3-pip \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1

# Set working directory
WORKDIR /app

# Set Python path for module imports
ENV PYTHONPATH=/app

# Copy requirements and install Python dependencies with BuildKit cache
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    python3 -m pip install --upgrade pip && \
    python3 -m pip install -r requirements.txt

# Copy source code
COPY src/ ./src/

# Copy example config (users should mount their own config)
COPY global.yaml.example /root/.autofix/global.yaml.example

# Create directories for mounted volumes
RUN mkdir -p /workspace /root/.ollama /root/.autofix/logs

# SLIM IMAGE: No model pre-pull by default
# Models will be pulled on first use (lazy loading)
# To pre-pull models, use docker-compose with init script or build Dockerfile.prepull

# Expose Ollama port (optional, for debugging)
EXPOSE 11434

# Define volumes
VOLUME ["/workspace"]
VOLUME ["/root/.ollama"]
VOLUME ["/root/.autofix"]

# Health check for Ollama service
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -f http://localhost:11434/api/tags || exit 1

# Start Ollama service and then run the watcher
# The watcher will monitor /workspace for code changes
CMD ["bash", "-c", "ollama serve & sleep 5 && python3 src/watcher.py /workspace"]
