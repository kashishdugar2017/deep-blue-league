FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DBL_STORE=firestore
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 "app:create_app()"
