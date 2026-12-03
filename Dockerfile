# Part (a) - Dockerfile for the CI/CD build failure prediction app

# 1. Small official Python base image
FROM python:3.12-slim

# 2. Don't write .pyc files; print logs immediately
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 3. Working directory inside the container
WORKDIR /app

# 4. Install Python dependencies with pip (copied first so Docker caches this layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. Copy the trained model and the inference script
COPY model.pkl .
COPY inference.py .

# 6. Folders the script reads from / writes to (filled by volume mounts)
RUN mkdir -p /input/data /output

# 7. Run inference when the container starts
CMD ["python", "inference.py"]
