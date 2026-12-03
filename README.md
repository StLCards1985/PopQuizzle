<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="app/web/public/brand/favicon-dark.svg">
    <img src="app/web/public/brand/favicon-light.svg" alt="PopQuizzle P logo" width="96">
  </picture>
  <h1>PopQuizzle</h1>
  <p>A responsive quiz app built with React, TypeScript, Vite, FastAPI, and SQLite.</p>
  <p><strong>Current release: 1.0</strong></p>
  <img src="docs/images/popquizzle-home.png" alt="Screenshot of the PopQuizzle home page" width="100%">
</div>

See [CHANGELOG.md](CHANGELOG.md) for the project's history.

## Architecture

- [Application architecture](docs/architecture/application-architecture.md) ([SVG diagram](docs/architecture/application-architecture.svg))
- [HTTP and HTTPS architecture](docs/architecture/http-https-architecture.md) ([SVG diagram](docs/architecture/http-https-architecture.svg))
- [Deployment notes](docs/deployment/README.md)
- [Product notes](docs/product/README.md)
- [Original product prompt](docs/product/original-product-prompt.txt)

## License

PopQuizzle is licensed under the [MIT License](LICENSE). Third-party dependencies and source materials retain their own licenses; see the question packs for their source references.

## Before publishing

The `.gitignore` excludes local databases, configuration secrets, dependencies, and image archives. QNAP image archives are kept under `release-assets/qnap/` and are not included in Git. Review `git status --short` and staged changes with `git diff --cached` before committing; ignore rules do not protect files already tracked or deliberately force-added. Review any custom database paths and backup files as well. Git commit author names and email addresses are public in a public repository; configure the identity you want to publish before committing. The license includes the copyright holder's name.

## Run locally

The commands below assume Windows PowerShell, Python 3.13, Node.js 22, and that your current directory is the parent of the project folder. If your clone has a different name, replace `PopQuizzle App` with that folder name.

### API service

```powershell
cd "PopQuizzle App\app\api"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:POPQUIZZLE_SECURE_COOKIES = "false" # local HTTP development only
python -m uvicorn popquizzle.main:app --app-dir src --reload
```

The API runs at `http://localhost:8000`.

### Web app

In a second terminal:

```powershell
cd "PopQuizzle App\app\web"
npm ci
npm run dev
```

Open `http://localhost:5173`.

By default, the API creates and seeds `quizly.db` in the PopQuizzle App folder on first startup, regardless of the API process's working directory. This filename is preserved so existing data remains available. Vite proxies `/api`, `/docs`, `/redoc`, and `/openapi.json` to the API service, so use the app and docs through `http://localhost:5173`. Restart Vite after changing its proxy configuration. Local HTTP development requires `POPQUIZZLE_SECURE_COOKIES=false` in the API process; never use this setting on an exposed deployment.

### Tests and build

With the API virtual environment active, run `python -m unittest discover -s tests -v` from `app\api`. The tests use a temporary database. From `app\web`, run `npm run build` to type-check and build the web app.

### Create the first owner

From `app\api`, with its virtual environment active and the **same database URL used by the server**, run:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m popquizzle.manage create-owner
```

Enter the username and password interactively; the password is not entered on the command line. The username must contain 3–32 letters, numbers, dots, underscores or hyphens; passwords must be 12–128 characters. Only one owner can be created; keep those credentials safe. This command initializes the database if needed. No owner is created automatically, and there is no public account setup endpoint.

Select **Admin** in the app and sign in. The owner can create additional administrators there. Administrators can review, approve, reject, edit, and delete questions; only the owner can add administrators. Sign out when finished. Sessions expire after 12 hours. Five unsuccessful password attempts temporarily lock that account for 15 minutes.

The API documentation and OpenAPI schema require an authenticated admin session. After signing in, use **API docs**, or visit `/docs` or `/redoc` on the same origin. To run protected changes from Swagger, call `GET /api/auth/me`, copy its `csrf_token`, and enter it in the `X-CSRF-Token` field for each protected operation. Requests must also have a same-origin `Origin` header; browser Swagger requests supply it automatically.

Each quiz question has a fresh 25-second timer. If time runs out, the answer is marked incorrect, the correct answer is shown, and the user can continue to the next question. The timer continues while the browser tab is in the background. Timing is enforced by the browser; it is not a tamper-proof server-side limit.

Choose **Easy**, **Moderate**, or **Hard** before starting a quiz. Only approved questions at that difficulty are included. If no questions match the selected topic and difficulty, choose another combination. Difficulty appears in new quiz results and history; older results have no recorded difficulty.

Each quiz selects up to 15 matching questions in a new random order. If fewer than 15 are available, the quiz uses all matching questions. Random selections can occasionally repeat, especially for small topics.

## Add questions

Open the app and choose **Add questions** in the top navigation. Enter a topic (choose an existing one or type a new one), choose its difficulty, write the question and four answer choices, then select the circle next to the correct choice. Enter a first and last name or initials before clicking **Add question**. The question is saved as pending and appears in quizzes only after an administrator approves it. The Admin screen shows the contributor's name or initials and difficulty; administrators can edit the difficulty.

### Bulk import from Excel

Only signed-in owners and administrators can import questions. In **Admin**, download the current Excel template and enter one question per row on the `Questions` sheet without changing the headers. For every row, provide a topic, question, four distinct answer choices, a correct answer that exactly matches one choice, either a first and last name or initials, and a difficulty of `Easy`, `Moderate`, or `Hard`. The template includes an instructions sheet and a difficulty dropdown. Older templates without the `Difficulty` column must be replaced with the current template.

Select the `.xlsx` file and choose **Preview workbook**. Correct any row errors in Excel and preview again; no questions are imported if any row is invalid. Then choose **Import and approve**. Imported questions are approved immediately and become available in quizzes. Imports are atomic, but duplicates are not automatically detected. Use text values rather than formulas; encrypted or macro-enabled workbooks are not supported. The limit is 1,000 question rows (including blank rows) and 5 MiB per file; expanded workbook contents are limited to 25 MiB and 200 ZIP members.

#### Prepared question packs

The [question-packs](question-packs/) folder contains original packs of 500 questions each for [Easy](question-packs/PopQuizzle%20Questions%20-%20Easy.xlsx), [Moderate](question-packs/PopQuizzle%20Questions%20-%20Moderate.xlsx), and [Hard](question-packs/PopQuizzle%20Questions%20-%20Hard.xlsx), plus additional packs of 1,000 questions each for [Easy](question-packs/PopQuizzle%20Additional%20Questions%20-%20Easy.xlsx), [Moderate](question-packs/PopQuizzle%20Additional%20Questions%20-%20Moderate.xlsx), and [Hard](question-packs/PopQuizzle%20Additional%20Questions%20-%20Hard.xlsx). The packs use CC0 material from [open-quiz-bank](https://github.com/tamino-martinius/node-open-quiz-bank) and, for the additional packs, [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access). Each workbook includes source references and difficulty notes. The packs were validated against the importer, not individually fact-checked; review answers and difficulty before importing. The additional packs were checked against the original packs, but reworded duplicates may remain and the app database was not checked.

These are separate files, not preloaded into the image or database. Keep them on the computer used to access PopQuizzle, then sign in as an owner or administrator and preview and import each file separately. Imports are immediately approved and do not detect duplicates against existing questions or prior imports. Renaming a pack does not require reimporting it.

Existing questions are migrated to approved when needed and assigned Easy when upgrading to difficulty support, without deleting questions or quiz history. Administrators can change individual difficulty levels. Back up the database before upgrading.

After completing a quiz, users can optionally add a first and last name or initials to their result, or skip this step. Saved names appear in quiz history.

Use the **Dark mode** button in the header to switch between light and dark themes. Your selection is saved in your browser. The G avatar uses a warmer treatment in light mode and its original colors in dark mode; the enlarged P favicon also follows the selected theme.

### Configuration compatibility

The API service accepts `POPQUIZZLE_DATABASE_URL`, `POPQUIZZLE_SECURE_COOKIES`, and `POPQUIZZLE_STATIC_DIR`. The former `QUIZLY_DATABASE_URL`, `QUIZLY_SECURE_COOKIES`, and `QUIZLY_STATIC_DIR` names still work; when both names are set, the `POPQUIZZLE_` value takes precedence. An explicitly configured relative database URL is still relative to the process's working directory. The existing database filename, session cookie, and browser theme key retain their old names so the rename does not discard data or preferences.

## Run with Docker

The GitHub Actions workflow publishes [`ghcr.io/stlcards1985/popquizzle:latest`](https://github.com/users/StLCards1985/packages/container/package/popquizzle) for `linux/amd64` and `linux/arm64`. The registry reference is lowercase as required by Docker image naming, while the GitHub account and product retain their capitalization. This is a multi-platform image index: Docker selects the matching image for the host, rather than one binary image running on every CPU. The TVS-h874 uses `linux/amd64`.

After the workflow has published the package, make it public from the package's **Package settings** if you want anonymous pulls. Otherwise, each user or NAS must authenticate to GHCR with a token that has `read:packages`.

Install Docker with the Compose plugin, copy the app folder to the device, and run from that folder to use the published image:

```powershell
docker pull ghcr.io/stlcards1985/popquizzle:latest
docker compose pull
docker compose up -d --no-build
```

The Compose file references the GHCR image. To build from source instead, run `docker compose up -d --build`.

The container listens on HTTP port 80; Compose publishes it on host port 80. **This is not HTTPS.** Secure cookies are enabled by default, so administrator login will not work over plain HTTP. For deployment, put the app behind an HTTPS reverse proxy with a valid certificate and access the app, API, and docs through the same HTTPS origin. Configure the proxy to preserve the original `Host` header and forward all paths, including `/api`, `/docs`, `/redoc`, and `/openapi.json`. Allow request bodies of at least 5 MiB for Excel uploads. Restrict access to the container's HTTP port so clients cannot bypass the proxy; for example, if the proxy runs on the same host, change the Compose port mapping to `"127.0.0.1:8081:80"` and proxy to port 8081. Do not expose the internal HTTP port to untrusted networks.

Create the owner against the running container's persistent database:

```powershell
docker compose exec -it popquizzle python -m popquizzle.manage create-owner
```

For QNAP Container Station, open an interactive terminal in the running PopQuizzle container and run `python -m popquizzle.manage create-owner`, or use the Compose command above on the host. Do not put credentials in the Compose file, environment variables, or shell history.

For local-only testing without an HTTPS proxy, explicitly set `POPQUIZZLE_SECURE_COOKIES: "false"` in the Compose service's `environment`, recreate the container, and access `http://localhost`. This disables secure cookies and must not be used on an exposed network.

Questions and quiz history are stored in the `quizly-data` Compose volume and remain when the container is stopped or recreated. The volume key deliberately retains its old name; the actual Docker volume name also depends on the Compose project. A new volume starts with seeded questions, and an existing database is not copied automatically. Avoid `docker compose down -v` unless you intend to delete that data.

For an offline transfer, export the locally selected platform image:

```powershell
docker compose build
New-Item -ItemType Directory -Force release-assets\qnap | Out-Null
docker save --output release-assets\qnap\popquizzle-image-1.0.tar ghcr.io/stlcards1985/popquizzle:latest
```

`docker save` exports only the platform image available locally; it does not preserve the multi-platform manifest. Prefer pulling from GHCR when the target can access the registry. To import the offline image:

```powershell
docker load --input release-assets\qnap\popquizzle-image-1.0.tar
docker compose up -d --no-build
```

The target device needs Docker and Compose, a free port 80, and an image compatible with its CPU architecture. Image archives are excluded from Git and are not included in a fresh clone. To stop the app, run `docker compose down`.

### QNAP Container Station

Use the [QNAP Compose file](deploy/qnap/compose.qnap.yaml), which references `ghcr.io/stlcards1985/popquizzle:latest`. Container Station or Docker selects the `linux/amd64` or `linux/arm64` image matching the NAS. The TVS-h874 uses `linux/amd64`. The GHCR package must be public for unauthenticated pulls; if it is private, configure registry credentials with a `read:packages` token. The older `popquizzle-qnap-1.0.tar` in `release-assets/qnap/` is an amd64-only archive, not the multi-platform image. The retained `quizly-image-0.1.tar` is an early build and lacks later admin and moderation features. Question packs are separate and are not preloaded.

#### Upgrade an existing installation

1. Back up the existing database and identify the **actual** volume or bind mount used at `/data`. In Dockhand or Container Station, inspect the existing container's mounts. From a host terminal, `docker inspect <old-container-name> --format '{{range .Mounts}}{{println .Name .Source .Destination}}{{end}}'` also lists them. Record the Docker volume name or the NAS directory mapped to `/data`.
2. Pull `ghcr.io/stlcards1985/popquizzle:latest` from the registry in Container Station, or use the Compose file to have Docker pull it. Only use the old tar archive on an amd64 NAS that cannot access GHCR.
3. Use the updated [QNAP Compose file](deploy/qnap/compose.qnap.yaml) in the existing Dockhand stack or Compose application, preserving any custom ports, environment, mounts, and healthcheck. Recreate the service using the new image; stop the old container before starting the replacement to avoid a port conflict. The service is named `popquizzle`. Remove the old container only after verifying the upgrade; never delete its data volume.
4. Ensure the new container mounts the **same actual** data storage at `/data`. The `quizly-data` key is intentionally unchanged, but changing the stack/project name creates a different default Docker volume. To use an existing named volume regardless of project name, replace the bottom volume declaration with the following and use the exact name recorded in step 1:

   ```yaml
   volumes:
     quizly-data:
       external: true
       name: your-existing-docker-volume-name
   ```

   For a bind mount, instead retain the exact existing NAS-directory-to-`/data` mapping under the service. Neither approach copies data; mounting the wrong location creates or shows a different database. The image still uses `/data/quizly.db`.
5. Keep the existing host port and HTTPS reverse-proxy settings. If the proxy targets the old container or service name rather than a host port, update its upstream to `popquizzle`. If a healthcheck was configured under the old service, carry it over to the new service; `/api/health` and the container's port 80 are unchanged.
6. Start the new service, refresh the browser, and verify existing questions, history, administrator login, and the 25-second quiz timer before removing the old container. Do **not** create a new owner or reimport question packs when reusing the existing database.

For a new installation, deploy [deploy/qnap/compose.qnap.yaml](deploy/qnap/compose.qnap.yaml), configure HTTPS, and create the first owner as described above. To use the optional question packs, review and import each workbook from the Admin screen.
