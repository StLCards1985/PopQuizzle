# Deployment

- The root [Dockerfile](../../Dockerfile) builds the React web app and FastAPI service into one image.
- The root [Compose file](../../compose.yaml) builds and runs that image for a standard Docker deployment.
- The [QNAP Compose file](../../deploy/qnap/compose.qnap.yaml) uses the prebuilt `popquizzle:1.0` image.
- QNAP image archives, when available locally, are stored in the repository's [`release-assets/qnap/`](../../release-assets/qnap/) folder and are excluded from Git.

See the deployment and upgrade procedures in the [project README](../../README.md).
