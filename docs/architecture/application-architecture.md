# PopQuizzle application architecture

```mermaid
flowchart LR
    Visitor["Quiz taker / contributor"]
    Admin["Owner / administrator"]
    Operator["Local operator"]
    Packs["Optional question packs<br/>six separate XLSX files<br/>review before import"]

    subgraph Browser["Browser"]
        UI["React + TypeScript<br/>Difficulty selection, up to 15 questions,<br/>results, history, submission"]
        Timer["25-second timer and feedback<br/>enforced in browser"]
        Theme["Light / dark theme<br/>saved browser preference;<br/>matching G avatar and P favicon"]
        AdminUI["Admin UI<br/>sign in, review, edit, delete,<br/>Excel import"]
        UI --- Timer
        UI --- Theme
    end

    subgraph Backend["FastAPI application"]
        Public["Public API<br/>random selection of up to 15 matching<br/>approved questions, scoring and history"]
        Auth["Authentication<br/>password verification, sessions,<br/>CSRF and origin checks"]
        Protected["Protected admin API and docs<br/>review, question management<br/>owner-only admin creation"]
        Import["Excel import<br/>template, preview, revalidation<br/>atomic approved batch"]
        ORM["Pydantic validation<br/>SQLAlchemy database sessions"]
        Public --> ORM
        Protected --> Auth
        Protected --> Import
        Import --> ORM
        Auth --> ORM
        Protected --> ORM
    end

    Bootstrap["Local create-owner command<br/>interactive, no public setup route"]

    subgraph Database["SQLite database"]
        Questions[("questions<br/>difficulty, pending / approved / rejected,<br/>active flag and contributor")]
        Results[("quiz_results<br/>score, difficulty, optional participant")]
        Accounts[("admins<br/>owner / admin, password hashes")]
        Sessions[("admin_sessions<br/>hashed session token,<br/>CSRF token and expiration")]
    end

    Visitor --> UI
    Admin --> AdminUI
    Packs -->|"selected locally for upload"| AdminUI
    UI -->|"same-origin JSON"| Public
    AdminUI -->|"session cookie, CSRF header;<br/>raw XLSX for import"| Protected
    AdminUI -->|"login / logout"| Auth
    Operator --> Bootstrap
    Bootstrap -->|"local database access"| Accounts
    ORM <--> Questions
    ORM <--> Results
    ORM <--> Accounts
    ORM <--> Sessions
```

## Key flows

- **Quiz:** For all topics or one selected topic, the public API randomly selects up to 15 active, approved questions matching the selected Easy, Moderate, or Hard difficulty. Smaller pools return all matching questions; random selections may repeat. The response is not cached. Each question starts a fresh 25-second browser timer, including while the tab is in the background. When time expires, the answer counts as incorrect and the correct answer is shown. The browser submits the presented question IDs; the API service validates the selection, enforces the 15-question limit, scores, and stores the result. The client-side timer is not tamper-proof.
- **Submission and review:** Anyone can submit a question with a difficulty and contributor name or initials. It remains pending until an administrator approves or rejects it. Only active, approved questions appear in public categories, quizzes, and scoring. Administrators can edit difficulty or deactivate questions.
- **Bulk import:** An owner or administrator downloads the template and uploads an XLSX for preview, then explicitly imports it. The API service revalidates the file and commits it atomically; valid rows are approved immediately and any errors reject the entire batch. Limits are 5 MiB uploaded, 25 MiB expanded, 200 ZIP members, and 1,000 question rows including blank rows. Formulas, macros, and encrypted workbooks are rejected; duplicates are not automatically detected.
- **Optional question packs:** Three original 500-question workbooks and three additional 1,000-question workbooks can be reviewed and imported one at a time. They are not bundled in the container or automatically inserted into SQLite; preview validates format, not factual accuracy. Source references are included in each workbook, and reworded duplicates may remain.
- **Administration:** The first owner is created interactively by a local command. The owner can create administrators. Admin access to question management and API documentation requires a server-side session; authenticated changes also require a CSRF token and same-origin request.
- **Appearance:** The browser stores the selected theme under the legacy `quizly-theme` key. A light-only filter recolors the existing G avatar, while dark mode retains the original image. The P favicon switches with the app theme using bundled SVG assets.
- **Storage:** SQLite holds questions, results, administrator accounts, and sessions. By default, local development uses `quizly.db` in the project folder regardless of the working directory. Startup migrates existing questions to approved when adding the status column and to Easy when adding difficulty. Older results have no recorded difficulty. Container deployments keep the existing `/data/quizly.db` path and `quizly-data` volume key to support upgrades; retaining the same actual volume or bind mount is essential.
- **Container distribution:** The GitHub Actions workflow publishes `ghcr.io/stlcards1985/popquizzle:latest` for `linux/amd64` and `linux/arm64`. Docker selects the matching platform image when pulling the manifest.

The current 1.0 release includes the 25-second timer. The previous 0.9 release retains the earlier 15-second timer.

See [HTTP and HTTPS architecture](http-https-architecture.md) for network boundaries and [README.md](../../README.md) for setup. The standalone rendering is [application-architecture.svg](application-architecture.svg).
