FROM ghcr.io/mealie-recipes/mealie:v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f
ARG RELEASE_ID
ARG SOURCE_SHA256
ARG BASE_COMMIT
LABEL org.opencontainers.image.title="Foodie" \
      org.opencontainers.image.base.name="ghcr.io/mealie-recipes/mealie:v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f" \
      org.opencontainers.image.revision="${BASE_COMMIT}+workingtree-${SOURCE_SHA256}" \
      io.foodie.release="${RELEASE_ID}" \
      io.foodie.source="https://foodie.jamal-dawson.com/foodie-source.tar.gz"
ENV BRANDING_NAME=Foodie \
    BRANDING_LOGO_PATH=/app/branding/foodie-icon.svg \
    THEME_LIGHT_PRIMARY="#142C38" \
    THEME_LIGHT_ACCENT="#6ED8C3" \
    THEME_LIGHT_SECONDARY="#F4C66A" \
    THEME_DARK_PRIMARY="#6ED8C3" \
    THEME_DARK_ACCENT="#6ED8C3" \
    THEME_DARK_SECONDARY="#F4C66A"
COPY frontend/ /opt/mealie/lib/python3.14/site-packages/mealie/frontend/
COPY backend/manifest.py /opt/mealie/lib/python3.14/site-packages/mealie/routes/spa/manifest.py
COPY branding/ /app/branding/
