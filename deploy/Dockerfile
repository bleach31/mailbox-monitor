FROM python:3.12-slim
WORKDIR /app
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && groupadd -g 10001 mailbox && useradd -u 10001 -g mailbox mailbox && mkdir /data && chown 10001:10001 /data
COPY server/mailbox_monitor ./mailbox_monitor
RUN python -m compileall -q /app/mailbox_monitor && chmod -R a+rX /app/mailbox_monitor
USER 10001:10001
CMD ["uvicorn","mailbox_monitor.main:from_env","--factory","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers","--limit-concurrency","32","--timeout-keep-alive","5"]
