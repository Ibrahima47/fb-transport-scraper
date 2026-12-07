# Image du scraper : Python 3.12 + uv + Chromium + Xvfb (Chrome tourne « avec fenêtre »
# dans un écran virtuel : Facebook bloque plus souvent le mode headless).
FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

ENV TZ=Africa/Dakar \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      chromium chromium-driver xvfb xauth tzdata fonts-liberation fonts-noto-color-emoji tini \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dépendances d'abord (couche mise en cache), puis le code.
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH" \
    CHROME_BIN=/usr/bin/chromium \
    CHROMEDRIVER=/usr/bin/chromedriver \
    CHROME_NO_SANDBOX=true \
    DATA_DIR=/app/data \
    FB_COOKIES_FILE=/app/secrets/fb_cookies.json

RUN useradd --create-home --uid 1000 scraper \
 && mkdir -p /app/data /app/secrets \
 && chown -R scraper:scraper /app/data /app/secrets
USER scraper
VOLUME ["/app/data", "/app/secrets"]

# Sain si un passage a eu lieu dans les 2 h 10 (intervalle de 59 min + marge).
HEALTHCHECK --interval=10m --start-period=15m \
  CMD test -n "$(find /app/data/etat.json -mmin -130 2>/dev/null)" || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["xvfb-run", "-a", "--server-args=-screen 0 1280x1000x24", "fbscraper", "boucle"]
