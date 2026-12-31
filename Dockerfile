FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY app ./app
COPY db/init ./db/init
COPY fixtures ./fixtures
COPY instruction.md ./instruction.md
USER nobody
EXPOSE 8080
CMD ["python3", "-B", "-m", "app.http_service"]
