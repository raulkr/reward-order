FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
ENV PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONHASHSEED=0
COPY versions.txt /tmp/versions.txt
RUN pip install --only-binary=:all: --no-cache-dir -r /tmp/versions.txt
RUN python -c 'import matplotlib.pyplot, sklearn, seaborn, pandas, scipy' && mkdir -p /app /workspace /logs/verifier
ENV PIP_NO_INDEX=1 PYTHONPATH=/workspace
