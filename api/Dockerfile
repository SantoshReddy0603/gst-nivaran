# API only: docker build -t gst-nivaran-api api && docker run -p 8000:8000 --env-file api/.env gst-nivaran-api
FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY kb kb
COPY samples samples
RUN useradd --system app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
