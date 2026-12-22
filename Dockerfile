FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ libc6-dev default-jdk-headless \
    && rm -rf /var/lib/apt/lists/*
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
WORKDIR /srv/codegrader/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /build/dist /srv/codegrader/frontend/dist

# Student code runs as this user, which cannot read the database or the signing key.
RUN useradd --system --no-create-home sandbox && mkdir -m 700 /data
ENV CODEGRADER_SANDBOX_USER=sandbox \
    CODEGRADER_DATABASE_URL=sqlite:////data/codegrader.db \
    CODEGRADER_JWT_SECRET_FILE=/data/jwt_secret
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
