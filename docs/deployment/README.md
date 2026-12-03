# Deployment

- The root [Dockerfile](../../Dockerfile) builds the React web app and FastAPI service into one image.
- The [GitHub Actions workflow](../../.github/workflows/publish-container.yml) publishes `ghcr.io/stlcards1985/popquizzle:latest` for `linux/amd64` and `linux/arm64` using the repository's `GITHUB_TOKEN`.
- The root [Compose file](../../compose.yaml) can pull the published image or build it from source.
- The [QNAP Compose file](../../deploy/qnap/compose.qnap.yaml) references the same multi-platform GHCR image.
- Make the package public in GitHub **Package settings** to allow anonymous pulls. Older QNAP image archives, when available locally, are stored in the repository's [`release-assets/qnap/`](../../release-assets/qnap/) folder and are excluded from Git; they are single-platform exports.

See the deployment and upgrade procedures in the [project README](../../README.md).
