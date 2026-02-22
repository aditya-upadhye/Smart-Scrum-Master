# ------------------------
# Stage 1: Builder
# ------------------------
    FROM python:3.10-slim AS builder

    # Environment configs for poetry
    ENV POETRY_NO_INTERACTION=1 \
        POETRY_VIRTUALENVS_IN_PROJECT=0 \
        POETRY_VIRTUALENVS_CREATE=0 \
        POETRY_CACHE_DIR=/tmp/poetry_cache
    
    # Install essential build tools only (NO OCR deps here)
    RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc curl build-essential && \
        rm -rf /var/lib/apt/lists/*
    
    # Install specific version of Poetry (optional but recommended for stability)
    RUN pip install --upgrade pip && pip install "poetry==1.8.2"
    
    # Set working directory and copy only required files for dependency resolution
    WORKDIR /app
    COPY pyproject.toml poetry.lock* ./
    RUN touch README.md
    RUN poetry install --no-root && rm -rf $POETRY_CACHE_DIR
    
    # ------------------------
    # Stage 2: Runtime Final
    # ------------------------
    FROM python:3.10-slim AS final
    
    # Use non-root user
    ARG SCRUM_USER=scrumsvc
    ARG SCRUM_UID=7007
    ARG SCRUM_GID=7007
    RUN addgroup --gid $SCRUM_GID $SCRUM_USER && \
        useradd -ms /bin/bash -u $SCRUM_UID -g $SCRUM_GID $SCRUM_USER
    
    # Create app directory and working context
    WORKDIR /app
    
    # Copy installed dependencies and code from builder
    COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
    COPY --from=builder /usr/local/bin /usr/local/bin
    COPY . .
    
    # Set module path for FastAPI app
    ENV PYTHONPATH=/app/src
    
    # Cache dirs for ML libraries (optional, good for future extension)
    RUN mkdir -p cachedir_joblib dspy_cache huggingface local_cache
    
    # Fix permissions and ownership
    RUN chown -R $SCRUM_USER:$SCRUM_GID /app && chmod -R g=u /app
    
    # Expose & switch to non-root user
    EXPOSE 8000
    USER $SCRUM_USER
    
    # Start Uvicorn app
    CMD ["uvicorn", "src.smart_scrum_master.main:app", "--host", "0.0.0.0", "--port", "8000"]
    