# PopQuizzle changelog

This history is reconstructed from the project conversation, using local dates. The current release is 1.0. Earlier releases have been renumbered consecutively from 0.9 backward; previous tag and archive names are shown using the updated numbering.

## Unreleased

- Fixed container startup when the image's configured database URL is present; project-root resolution is now used only for the local default database path.
- Moved the application into `app/web` and `app/api`, grouped administration UI and import components under a feature directory, and organized architecture, product, deployment, question-pack, QNAP configuration, and image archive files into dedicated folders.
- Added a GitHub Actions workflow to publish `ghcr.io/stlcards1985/popquizzle:latest` as a multi-platform Linux image for amd64 and arm64.

## 1.0 — 2026-12-02 — First stable release

- Increased the per-question timer from 15 to 25 seconds. Previous release 0.9 retains the 15-second timer.
- Renumbered the current application from the former 1.8 label to 1.0 and mapped the preceding release history consecutively from 0.9 to 0.1.
- Confirmed the frontend package version is 1.0.0 and updated Docker Compose image tags, architecture documents, diagrams, and deployment instructions.
- Published `popquizzle-qnap-1.0.tar` with the `popquizzle:1.0` tag. The image payload is unchanged and was tested locally before renumbering; QNAP import has not been verified. Earlier archives are retagged to match their new 0.x version numbers.
- Added the MIT License and documented third-party licensing.
- Excluded local databases, backups, secrets, dependencies, build output, and image archives from Git; clarified setup, image availability, and GitHub publishing guidance.

## 0.9 — 2026-11-24 — Local storage and theme polish

- Made the default local `quizly.db` path the project folder, independent of the backend's working directory. Explicit database URLs and the existing QNAP `/data/quizly.db` configuration are unchanged.
- Removed older QNAP image archives from the project folder; the PopQuizzle 0.8 QNAP archive remains.
- Recolored the G avatar in light mode to complement the warm theme, while keeping its dark-mode appearance unchanged.
- Added a prominent P favicon that follows the selected light or dark app theme.
- Updated the architecture documents and diagrams, README, and Compose image tags.
- Validated the image upgrade from release 0.8 using isolated data before release renumbering.
- Renumbered the previous QNAP image archive and Docker tag to `popquizzle-qnap-0.9.tar` and `popquizzle:0.9`. Its image payload is unchanged; QNAP import has not been verified.

## 0.8 — 2026-11-24 — PopQuizzle rename

- Established PopQuizzle as the app's name across the interface, API documentation, question packs, diagrams, and deployment documentation. Retained the custom G avatar.
- Added `POPQUIZZLE_*` configuration names with `QUIZLY_*` fallbacks; retained the existing database filename, session cookie, theme key, and Compose volume key for compatibility.
- Renamed the Compose service to `popquizzle` and the image to `popquizzle:0.8`. Existing deployments must retain the actual data volume or bind mount and stop the old service before starting the new one.
- Renumbered the previous QNAP image archive and Docker tag to `popquizzle-qnap-0.8.tar` and `popquizzle:0.8`. Its image payload is unchanged; QNAP import has not been verified.

## 0.7 — 2026-11-23 — Quiz question selection

- Select up to 15 approved questions in random order each time a quiz starts, respecting the chosen topic and difficulty. Smaller pools use all matching questions.
- Limit quiz submissions to 15 questions. Previous release 0.6 predates this change.
- Prepared three additional optional packs of 1,000 questions per difficulty, checked against the earlier packs and validated for import but not individually fact-checked. Reworded duplicates may remain.
- Built `quizly-qnap-0.7.tar` for Linux/amd64 in the traditional Docker archive layout and updated both Compose files to use `quizly:0.7`. The archive was loaded and tested locally; QNAP import has not been verified.
- Updated the application and HTTP/HTTPS architecture documents and deployment instructions.

## 0.6 — 2026-11-22 — Quiz timer

- Increased the per-question timer from 10 to 15 seconds. The QNAP 0.5 image retains the earlier timer.
- Built `quizly-qnap-0.6.tar` for Linux/amd64 in the traditional Docker archive layout and updated both Compose files to use `quizly:0.6`. The archive was loaded and tested locally; QNAP import has not been verified.
- Updated the application and HTTP/HTTPS architecture documentation and deployment instructions for the timer.

## 0.5 — 2026-11-22 — Difficulty and question packs

- Added Easy, Moderate, and Hard difficulty selection for quizzes, new questions, administrator edits, and Excel imports. New quiz results record the selected difficulty.
- Migrated existing questions to Easy. Older quiz results retain an unknown difficulty; administrators can reclassify questions.
- Added a required Difficulty column to the Excel template; older templates must be replaced. The QNAP 0.4 image predates difficulty support.
- Prepared three optional Excel packs containing 500 questions per difficulty across 15 topics, adapted from the CC0 open-quiz-bank. Import validation passed, but the questions were not individually fact-checked. Packs are not automatically imported or included in the container.
- Built `quizly-qnap-0.5.tar` for Linux/amd64 in the traditional Docker archive layout and updated both Compose files to use `quizly:0.5`. The archive was loaded and tested locally; QNAP import has not been verified.
- Updated the application and HTTP/HTTPS architecture diagrams and deployment instructions for difficulty and optional question packs.

## 0.4 — 2026-11-22 — Excel import and QNAP image

- Added owner- and administrator-only Excel bulk import with a downloadable template, row validation, preview, and all-or-nothing import. Confirmed imports are approved immediately.
- Added upload and workbook size limits and rejected formulas, macros, and encrypted workbooks. Each question still requires a contributor name or initials.
- Built `quizly-qnap-0.4.tar` for Linux/amd64 in the traditional Docker archive layout, and updated the QNAP and source-build Compose files to use `quizly:0.4`. Previous release 0.3 predates bulk import.
- Updated the application and HTTP/HTTPS architecture diagrams, README, and QNAP upgrade instructions for Excel import. The new archive was tested locally; import on QNAP itself has not been verified.

## 0.3 — 2026-11-22

### Administration and security

- Added owner and administrator accounts. The first owner is created interactively with a local command; only the owner can add administrators.
- Added an Admin screen for signing in, reviewing questions, editing and deleting questions, and creating administrators.
- Protected API documentation, the OpenAPI schema, and question-management endpoints with administrator authentication.
- Added salted password hashing, expiring server-side sessions, secure-by-default `HttpOnly` cookies, CSRF tokens, same-origin checks, and temporary lockout after repeated failed logins.
- Routed local development API and documentation requests through the Vite proxy to keep browser requests same-origin.

### Question approval

- Changed public question submissions to enter a pending review queue. Administrators can approve or reject submissions before they become available to quiz takers.
- Limited public categories, quizzes, and scoring to active, approved questions.
- Added a database migration that marks existing questions as approved while preserving questions and quiz history.
- Changed the submission form to explain that questions require approval.
- Included the presented question IDs in quiz submissions so newly approved questions do not change the total of an in-progress quiz.

### QNAP image and documentation

- Built `quizly-qnap-0.3.tar` for Linux/amd64 using a traditional Docker archive layout and updated `compose.qnap.yaml` to use the `quizly:0.3` image.
- Documented HTTPS reverse-proxy setup, owner creation, persistent storage, migration, and QNAP upgrade steps. The proxy is separate from the Compose files; the container itself serves HTTP.
- Updated the application and HTTP/HTTPS architecture diagrams in both Markdown and SVG formats.
- Loaded and tested the updated QNAP image locally, including login and moderation; import on an actual QNAP was not verified. The older `quizly-image-0.1.tar` and `quizly-qnap-legacy.tar` do not contain these updates.

## 0.2 development — 2026-11-21

### Appearance and quiz timing

- Replaced the placeholder initials avatar with the fiery G image.
- Added a light/dark theme toggle, saved the selection in the browser, and updated the palette to orange and gold.
- Added a 10-second timer for every quiz question. A timeout counts as incorrect, reveals the correct answer, and lets the user continue. The timer is browser-enforced and is not tamper-proof.

### QNAP compatibility

- Created `quizly-qnap-legacy.tar` in a traditional Docker archive layout and added a QNAP-specific Compose file for the x86-64 TVS-h874 after an import-format error.
- Tested the archive locally; QNAP import was not verified. This archive predates the later appearance, timer, authentication, and approval changes.

## 0.1 — 2026-11-20

### Initial application

- Built the React, TypeScript, and Vite frontend and FastAPI, SQLAlchemy, and SQLite backend.
- Added seeded questions, topic selection, immediate answer feedback, quiz scoring, results, history, responsive layouts, and question-management API endpoints.
- Added a user-friendly **Add questions** form with topic entry, answer choices, and correct-answer selection. Questions were initially available immediately; approval was added later.
- Added optional participant names or initials to completed quiz results and required contributor names or initials for submitted questions, including database migration support.

### Architecture and deployment

- Created application and HTTP/HTTPS architecture diagrams in Markdown and SVG.
- Added a single-image Docker deployment, a Compose file using port 80, and persistent SQLite storage under `/data`.
- Documented how to replace the Docker-managed data volume with a host directory; existing data must be migrated separately.
