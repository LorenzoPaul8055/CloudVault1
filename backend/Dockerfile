
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install the project's existing Python dependencies
COPY requirements.txt ./requirements.txt

RUN python -m pip install --no-cache-dir \
    -r requirements.txt

# Create a non-root Linux user
RUN groupadd --system cloudvault \
    && useradd --system \
        --gid cloudvault \
        --create-home cloudvault \
    && mkdir -p /app/storage \
    && chown -R cloudvault:cloudvault /app

# Copy only application source code
COPY --chown=cloudvault:cloudvault app/ ./app/

USER cloudvault

EXPOSE 8000

CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000"]
