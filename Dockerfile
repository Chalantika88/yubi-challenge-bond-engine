# Pinned base image -> reproducible build. Runtime uses the Python stdlib only,
# so there are no third-party packages to drift (see requirements.lock.txt).
FROM python:3.12.8-slim

ENV PYTHONHASHSEED=0 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app
COPY src/ src/
COPY tests/ tests/
COPY data/ data/

# Default command: price the sample book, run invariant self-checks, benchmark.
CMD ["python", "-m", "bondengine", "demo"]
