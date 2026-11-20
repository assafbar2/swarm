# Keep PYTHON_VERSION equal to .python-version.
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# .dockerignore keeps .env out. The key comes in at run time (--env-file .env).
COPY . .

RUN useradd --create-home --uid 1000 swarm \
    && mkdir -p data \
    && chown swarm:swarm data
USER swarm

EXPOSE 8765
CMD ["python", "-m", "swarm", "serve", "--host", "0.0.0.0", "--port", "8765"]
