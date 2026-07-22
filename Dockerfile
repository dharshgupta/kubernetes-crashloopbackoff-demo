# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# Minimal container image for the demo Flask application.
# Uses a slim Python base image to keep the footprint small.
# ---------------------------------------------------------------------------
FROM python:3.12-slim

# Prevent Python from writing .pyc files and enable unbuffered logging so that
# application logs are flushed immediately (important for `kubectl logs`).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Create and switch to a dedicated application directory.
WORKDIR /app

# Install dependencies first to take advantage of Docker layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application source code.
COPY app.py .

# Document the port the application listens on. This is informational only;
# the actual port is driven by the APP_PORT environment variable at runtime.
EXPOSE 5000

# Run as a non-root user for better security posture.
RUN useradd --create-home --uid 10001 appuser
USER appuser

# Start the application. The process will crash immediately if APP_PORT is not
# provided (this is the intentional bug this repository demonstrates).
CMD ["python", "app.py"]
