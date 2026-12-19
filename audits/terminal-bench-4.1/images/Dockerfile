ARG BASE
FROM ${BASE}
ARG MINOR
COPY requirements${MINOR}.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check uv==0.10.12 && uv pip install --no-cache --system -r /tmp/requirements.txt
ENV LITELLM_LOCAL_MODEL_COST_MAP=True PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /app /logs/verifier /output /workspace
WORKDIR /app
