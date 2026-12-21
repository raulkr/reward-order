FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONHASHSEED=0
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir reasoning-gym==0.1.25 pytest && mkdir -p /workspace /logs/verifier && python -c 'import reasoning_gym'
ENV PIP_NO_INDEX=1
