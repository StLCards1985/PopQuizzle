FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS web-build
WORKDIR /build
COPY app/web/package.json app/web/package-lock.json ./
RUN npm ci --fetch-retries=5
COPY app/web/index.html app/web/tsconfig.json app/web/vite.config.ts ./
COPY app/web/src/ ./src/
COPY app/web/public/ ./public/
RUN npm run build

FROM python:3.13-slim-bookworm
LABEL org.opencontainers.image.source="https://github.com/StLCards1985/PopQuizzle-App" \
      org.opencontainers.image.description="PopQuizzle quiz application" \
      org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    QUIZLY_DATABASE_URL=sqlite:////data/quizly.db \
    QUIZLY_STATIC_DIR=/app/static \
    PYTHONPATH=/app/src
WORKDIR /app
COPY app/api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/api/src/ ./src/
COPY --from=web-build /build/dist ./static
RUN mkdir -p /data
EXPOSE 80
CMD ["uvicorn", "popquizzle.main:app", "--host", "0.0.0.0", "--port", "80"]
