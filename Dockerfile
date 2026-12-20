FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sitegate sitegate
COPY data/sim data/sim
COPY data/frames data/frames
COPY web web
RUN useradd -m app && mkdir var && chown app var
USER app
ENV PORT=8000
# the host's proxy sets X-Forwarded-For, which the per-visitor limit reads
CMD ["sh", "-c", "exec uvicorn sitegate.api:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'"]
