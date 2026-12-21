FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app backend/app
COPY backend/config backend/config
COPY sample_data sample_data
WORKDIR /app/backend
ENV BACKEND_HOST=0.0.0.0 BACKEND_PORT=8000
EXPOSE 8000
CMD ["python", "-m", "app.serve"]

