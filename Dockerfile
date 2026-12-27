FROM python:3.12-slim

RUN useradd --create-home --uid 1000 voishy
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2

# The large, rarely changed parts come first, so that an update stays small.
COPY constraints.txt .
# The CPU build. Its other packages come from PyPI in the next step.
RUN pip install --no-deps -c constraints.txt torch torchaudio --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml README.md ./
COPY src/voishy_api/__init__.py src/voishy_api/
RUN pip install -c constraints.txt .[model]

USER voishy
COPY src/voishy_api/download.py /tmp/
RUN python /tmp/download.py

COPY src src
# From here on nothing is downloaded.
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1
# The nearest proxy may name the visitor's address: this computer and Docker's own networks.
ENV FORWARDED_ALLOW_IPS=127.0.0.1,172.16.0.0/12,192.168.0.0/16
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/health')"]
# At most 40 connections: half-finished uploads would otherwise fill the memory.
CMD ["uvicorn", "voishy_api.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--limit-concurrency", "40"]
