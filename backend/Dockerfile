FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN useradd -m propwise && mkdir -p /app/data/uploads && chown -R propwise /app
USER propwise
EXPOSE 8000
# Trust X-Forwarded-For from nginx so the rate limit sees real client IPs. Safe only because compose does not
# publish this port: the API is reachable through nginx alone.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
