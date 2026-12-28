FROM python:3.12-slim AS base

RUN useradd --create-home --uid 1000 voishy
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1


FROM base AS scorer

# The large, rarely changed parts come first, so that an update stays small.
COPY constraints.txt .
# The CPU build. Its other packages come from PyPI in the next step.
RUN pip install --no-deps -c constraints.txt torch torchaudio --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml README.md ./
COPY src/voishy/__init__.py src/voishy/
RUN pip install -c constraints.txt .[model]

USER voishy
COPY src/voishy/scorer/download.py /tmp/
RUN python /tmp/download.py

COPY src src
# From here on nothing is downloaded.
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 VOISHY_ROLE=scorer
EXPOSE 8000
# Healthy means that the model is loaded, not only that something answers.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --start-interval=2s \
    CMD ["python", "-c", "import json, sys, urllib.request as r; sys.exit(not json.load(r.urlopen('http://127.0.0.1:8000/internal/status'))['ready'])"]
# One process: a second one would load the model again.
CMD ["gunicorn", "voishy.wsgi", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", \
     "--worker-tmp-dir", "/dev/shm", "--no-control-socket"]


FROM base AS web

COPY constraints.txt pyproject.toml README.md ./
COPY src/voishy/__init__.py src/voishy/
RUN pip install -c constraints.txt .

COPY manage.py ./
COPY src src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 VOISHY_ROLE=web
RUN VOISHY_SECRET_KEY=unused VOISHY_DB_PASSWORD=unused python manage.py collectstatic --noinput
USER voishy
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=6s --start-period=60s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/live')"]
# One process: the limits are counted in its memory.
CMD ["sh", "-c", "if [ $VOISHY_ROLE = web ]; then python manage.py migrate --noinput || exit 1; fi; \
     exec gunicorn voishy.wsgi --bind 0.0.0.0:8000 --workers 1 --threads 16 \
     --worker-tmp-dir /dev/shm --no-control-socket"]
