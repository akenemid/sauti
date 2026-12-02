# Sauti — moteur vocal privé. Compatible Hugging Face Spaces (port 7860) et tout hôte Docker.
FROM python:3.13-slim
LABEL org.opencontainers.image.source="https://github.com/akenemid/sauti" org.opencontainers.image.title="Sauti — moteur vocal privé" org.opencontainers.image.version="1.0.0"
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models/.hf \
    SAUTI_MODELS=/models SAUTI_ASR=1b SAUTI_MT=none PORT=7860
RUN useradd -m -u 1000 sauti && mkdir -p /models /srv && chown -R sauti:sauti /models /srv
WORKDIR /srv
COPY --chown=sauti:sauti requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=sauti:sauti app.py sauti_lid.py sauti_mt.py sauti_lid.npz fetch_models.py ./
USER sauti
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT','7860'), timeout=4)"
CMD ["sh", "-c", "python fetch_models.py && exec uvicorn app:app --host 0.0.0.0 --port ${PORT} --workers 1 --no-server-header"]
