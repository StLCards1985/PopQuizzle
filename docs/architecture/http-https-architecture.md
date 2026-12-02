# PopQuizzle HTTP and HTTPS architecture

```mermaid
flowchart LR
    subgraph Production["Deployment: HTTPS reverse proxy required for secure admin login"]
        PBrowser["Browser<br/>React UI / admin / docs<br/>theme, avatar and P favicon<br/>select local XLSX"]
        Proxy["HTTPS reverse proxy<br/>configured separately"]
        Container["PopQuizzle container<br/>static UI + FastAPI :80<br/>random quizzes: up to 15"]
        Volume[("SQLite in /data<br/>named volume or host mount")]
        PBrowser <-->|"HTTPS: UI, API, docs, XLSX"| Proxy
        Proxy <-->|"HTTP: private upstream"| Container
        Container <-->|"local filesystem"| Volume
    end

    subgraph Development["Local development"]
        DBrowser["Browser<br/>localhost:5173<br/>theme, avatar and P favicon"]
        Vite["Vite :5173<br/>web app + proxy"]
        API["FastAPI :8000<br/>random quizzes: up to 15"]
        DevDB[("SQLite<br/>local filesystem")]
        DBrowser <-->|"HTTP: UI, /api and docs"| Vite
        Vite <-->|"HTTP: proxy /api and docs"| API
        API <-->|"local filesystem"| DevDB
    end

    External["External assets<br/>Google Fonts; jsDelivr for API docs"]
    PBrowser <-->|"HTTPS"| External
    DBrowser <-->|"HTTPS"| External

    classDef https fill:#e7f7ee,stroke:#238856,color:#242424;
    classDef http fill:#fff0e9,stroke:#e86543,color:#242424;
    classDef local fill:#f1f3f6,stroke:#687583,color:#242424;
    class Proxy,External https;
    class Vite,API,Container http;
    class Volume,DevDB local;
    linkStyle 0,6,7 stroke:#238856,stroke-width:3px;
    linkStyle 1,3,4 stroke:#e86543,stroke-width:3px;
    linkStyle 2,5 stroke:#687583,stroke-width:2px,stroke-dasharray:5 5;
```

**Legend:** green = HTTPS; orange = HTTP; dashed gray = local filesystem access.

## Deployment

- The reverse proxy is **not included** in the Compose files. Configure a valid HTTPS certificate, preserve the original `Host`, and forward the UI, `/api`, `/docs`, `/redoc`, and `/openapi.json` on the same origin. Allow request bodies of at least 5 MiB for Excel preview and import.
- The container itself serves HTTP on port 80. The supplied Compose file publishes host port 80; restrict or change that mapping to prevent direct access that bypasses the proxy.
- Admin sessions use `HttpOnly`, `SameSite=Strict`, secure-by-default cookies. Protected changes require a CSRF header and matching `Origin`. The first owner is created locally in the API service's Python environment, not over HTTP.
- Excel preview and import send the selected local workbook, including optional question packs, as a raw XLSX request body over the same authenticated origin; the application rejects uploads over 5 MiB. Packs are not part of the image and are not imported automatically.
- The 25-second question timer runs in the browser in both deployment and development; it is not enforced by the server or reverse proxy. Release 1.0 includes this timer; the previous 0.9 release retains the 15-second timer.
- The selected light or dark theme is stored in the browser. The theme controls the G avatar treatment and the P favicon; both assets are delivered with the web app, without an external image service.
- In both setups, FastAPI selects up to 15 approved questions randomly for the requested topic and difficulty, returns them with `Cache-Control: no-store`, and enforces the 15-question submission limit. Smaller pools return fewer questions and random selections can repeat.
- SQLite at `/data/quizly.db` persists through a Docker volume or host directory; it is not a network database. Retain the same actual volume or host directory during an upgrade.

## Local development and external resources

- The browser uses the Vite origin on port 5173. Vite serves the web app and proxies `/api`, `/docs`, `/redoc`, and `/openapi.json` to FastAPI on port 8000, rather than making cross-origin browser API requests.
- Local HTTP admin testing requires `POPQUIZZLE_SECURE_COOKIES=false`; the legacy `QUIZLY_SECURE_COOKIES` name remains supported. Never disable secure cookies on an exposed deployment. By default, local SQLite is `quizly.db` in the project folder; explicitly configured relative database URLs remain relative to the API process's working directory.
- The browser requests Google Fonts over HTTPS. Swagger UI and ReDoc load their default assets from jsDelivr over HTTPS when their protected documentation pages are opened.

See [README.md](../../README.md) for setup and [http-https-architecture.svg](http-https-architecture.svg) for the standalone rendering.
