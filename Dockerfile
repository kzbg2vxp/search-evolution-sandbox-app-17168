FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY app/ /app/app/
COPY instruction.md task.yaml /app/
RUN python3 -c "import app.searchsvc; print('searchsvc import ok')"
CMD ["python3", "-m", "app.cli", "wireless headphones"]
