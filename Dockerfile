FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py client.py db.py config.py ./
COPY commands/ ./commands/
COPY ui/ ./ui/

ENV PYTHONUNBUFFERED=1
CMD ["python", "main.py"]