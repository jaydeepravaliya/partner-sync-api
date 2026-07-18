FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY partner_sync ./partner_sync
RUN pip install --no-cache-dir -e .

EXPOSE 8000

CMD ["uvicorn", "partner_sync.main:app", "--host", "0.0.0.0", "--port", "8000"]
