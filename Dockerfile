# Exact Python patch tag; see README for immutable digest verification limitations.
FROM python:3.13.5-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /app
COPY requirements.txt ./
# Install only the explicitly pinned dependency set. pip check detects missing requirements.
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps -r requirements.txt \
    && python -m pip check
COPY src ./src
COPY config ./config
COPY data ./data
COPY ml ./ml
COPY frontend/static ./frontend/static
COPY benchmarks ./benchmarks
RUN mkdir -p /app/runtime && chown -R 10001:10001 /app/runtime
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "src.release_demo"]
