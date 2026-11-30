FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY mcp_server/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY mcp_server/ /app/mcp_server/
COPY seed/ /app/seed/

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin yoda \
    && mkdir -p /app/data && chown -R yoda /app/data
USER 10001

ENV MCP_HOST=0.0.0.0 CHROMA_DIR=/app/data/chroma KB_METADATA_FILE=/app/data/metadata.json UPLOAD_DIR=/app/data/uploads
EXPOSE 8001
CMD ["uvicorn", "mcp_server.server:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers"]
