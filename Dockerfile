FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
	&& apt-get install -y --no-install-recommends build-essential gcc libpq-dev curl \
	&& rm -rf /var/lib/apt/lists/*

# Install dependencies first for better cache use
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip \
	&& pip install --no-cache-dir -r /app/requirements.txt

# Copy project
COPY . /app

# Use a non-root user for safety
RUN useradd -m appuser || true
RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Default entrypoint will run migrations then start the server (see entrypoint.sh)
ENTRYPOINT ["/app/entrypoint.sh"]

# Default command is to run the entrypoint which will start Django
CMD [""]