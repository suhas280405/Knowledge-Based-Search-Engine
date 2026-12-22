# Candidate Linux build; target-runtime verification is tracked in Orange O1.3.
FROM python:3.12.16-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=true POETRY_NO_INTERACTION=1 \
    HF_HOME=/app/.cache/huggingface EMBEDDING_MODEL_DEVICE=cpu \
    EMBEDDING_LOCAL_FILES_ONLY=true EMBEDDING_PROVIDER=cloudflare STORAGE_ROOT=/app/runtime/cloudflare/data \
    DATA_DIR=/app/runtime/cloudflare/data/vectorstore GRADIO_TEMP_DIR=/app/runtime/gradio \
    CORS_ORIGINS=[] GRADIO_ANALYTICS_ENABLED=false ANONYMIZED_TELEMETRY=False \
    OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false PORT=7860 \
    TEMP=/app/tmp TMP=/app/tmp TMPDIR=/app/tmp
WORKDIR /app
# Keep the build tool outside the application's locked environment.
RUN python -m venv /opt/poetry && /opt/poetry/bin/pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock README.md ./
RUN /opt/poetry/bin/poetry install --only main --no-root
COPY src/ src/
COPY prototype-2/ prototype-2/
COPY examples/demo/ examples/demo/
COPY screenshots/o3-desktop.png screenshots/o3-desktop.png
COPY scripts/prepare_models.py scripts/prepare_models.py
COPY scripts/prepare_demo_samples.py scripts/prepare_demo_samples.py
COPY deploy.py ./
RUN useradd --uid 1000 --create-home demo && mkdir -p runtime tmp && chown -R demo:demo /app
USER demo
EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=120s --start-period=180s \
    CMD /app/.venv/bin/python -c "from urllib.request import urlopen; import os; urlopen('http://127.0.0.1:'+os.environ.get('PORT','7860')+'/ready',timeout=110)"
CMD ["/app/.venv/bin/python", "-B", "deploy.py"]

# Optional offline acceptance image. The final default image excludes test inputs.
FROM runtime AS verification
ENV EMBEDDING_PROVIDER=local
RUN /opt/poetry/bin/poetry install --with local-embeddings --no-root
RUN .venv/bin/python scripts/prepare_models.py
COPY --chown=demo:demo tests/ tests/
COPY --chown=demo:demo examples/r7_dataset.json examples/r7_dataset.json
COPY --chown=demo:demo scripts/verify_environment.py scripts/verify_core.py scripts/evaluate_r7.py scripts/measure_deployment.py scripts/verify_startup.py scripts/
COPY --chown=demo:demo start_enhanced_app.py ./
RUN .venv/bin/python -B scripts/verify_core.py --container \
    && .venv/bin/python -B scripts/measure_deployment.py

FROM runtime AS production
ENV STORAGE_PROVIDER=supabase MAX_ACTIVE_REQUESTS=4 MAX_CONCURRENT_GENERATIONS=1
