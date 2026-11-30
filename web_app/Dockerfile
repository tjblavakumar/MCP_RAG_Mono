FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY web_app/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY web_app/ /app/web_app/
COPY templates/ /app/templates/
COPY static/ /app/static/

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin yoda \
    && mkdir -p /app/data /app/webdata && chown -R yoda /app/data /app/webdata
USER 10001

ENV APP_HOST=0.0.0.0 UPLOAD_DIR=/app/data/uploads ACCESS_CONTROL_DB=/app/webdata/access_control.db
EXPOSE 8002
CMD ["uvicorn", "web_app.main:app", "--host", "0.0.0.0", "--port", "8002", "--proxy-headers"]
