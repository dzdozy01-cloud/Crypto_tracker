# Use highly optimized and secure Python 3.11 slim runtime image
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /app

# Configure environment variables to optimize Python runtime for containerized environments
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080

# Install system dependencies required for runtime stability and secure network handshakes
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the entire application source code
COPY . .

# Create a non-root user for strict enterprise container security
RUN useradd -m botuser && chown -R botuser:botuser /app
USER botuser

# Expose port 8080 so Northflank's load balancer can successfully probe the HTTP health check endpoint
EXPOSE 8080

# Launch the application
CMD ["python", "main.py"]
