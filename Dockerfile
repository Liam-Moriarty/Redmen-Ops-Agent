FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src:/app/vendor \
    PIP_NO_CACHE_DIR=1

ARG REQUIREMENTS=requirements.txt
# Set to 1 by the tests service only: the source checks call git.
ARG INSTALL_GIT=0
# Release metadata, passed by the build workflow.
ARG VERSION=0.0.0-local
ARG REVISION=unknown
ARG SOURCE=unknown
ENV REDMEN_OPS_VERSION=$VERSION
LABEL org.opencontainers.image.version=$VERSION \
      org.opencontainers.image.revision=$REVISION \
      org.opencontainers.image.source=$SOURCE

WORKDIR /app

RUN if [ "$INSTALL_GIT" = "1" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends git \
      && rm -rf /var/lib/apt/lists/* \
      && git config --system --add safe.directory /app; \
    fi

COPY requirements.txt requirements-dev.txt ./
RUN pip install -r ${REQUIREMENTS}

COPY src ./src
COPY vendor ./vendor
COPY adk_apps ./adk_apps

RUN useradd --uid 1000 --create-home app \
    && mkdir -p /data \
    && chown app:app /data
USER app

CMD ["python", "-m", "redmen_ops"]
