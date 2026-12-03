FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --system lab
COPY --chown=lab:lab producer.py consumer.py ./
USER lab
