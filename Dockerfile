# Imagem da demonstração pública (Render free; a porta vem da variável PORT).
FROM python:3.12-slim
RUN useradd -m -u 1000 eco
WORKDIR /app
# Roda direto do código-fonte: eco/static e knowledge/ ficam no lugar que o app espera.
COPY --chown=eco eco ./eco
COPY --chown=eco knowledge ./knowledge
RUN pip install --no-cache-dir "fastapi>=0.110" "uvicorn>=0.29" && mkdir -p /app/data && chown eco /app/data
USER eco
ENV ECO_DB=/app/data/eco.db
EXPOSE 10000
CMD ["sh", "-c", "uvicorn eco.app:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips=*"]
