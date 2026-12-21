FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -M hs && mkdir /data /vault && chown hs /data /vault
COPY core core
COPY web web
COPY assets assets
COPY manage.py server.py ./
COPY deploy/start.sh /app/start.sh
USER hs
CMD ["sh","/app/start.sh"]
