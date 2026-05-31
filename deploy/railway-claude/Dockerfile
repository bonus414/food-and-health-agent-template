FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir -e .
ENV PYTHONPATH=/app
CMD ["python", "deploy/railway-claude/app.py"]
