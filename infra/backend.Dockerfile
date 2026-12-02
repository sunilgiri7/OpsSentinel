FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY manage.py .
COPY opssentinel opssentinel
COPY foundation foundation
COPY activity activity
COPY documents documents
COPY contracts contracts
COPY assurance assurance
COPY ai_gateway ai_gateway
COPY docs/api docs/api
