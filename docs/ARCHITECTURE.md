# AfterClass architecture

AfterClass uses a client-side React app and a single FastAPI service. Local development runs on loopback. The container templates put Nginx in front of the same API and serve the Vite build. The backend uses SQLAlchemy and Alembic with SQLite. Browser tests use isolated storage.

## System

```mermaid
flowchart LR
    Browser["React and TypeScript PWA"]
    Entry["Vite development proxy or Nginx"]
    API["FastAPI routes and services"]
    DB[("SQLite via SQLAlchemy")]
    Disk[("Private photo storage")]
    Mail["Development outbox or SMTP"]
    Browser -->|"HTTP and WebSocket"| Entry
    Entry -->|"API and protected media"| API
    API --> DB
    API --> Disk
    API --> Mail
```

## Authentication and authorization

```mermaid
flowchart TD
    Register["Register with campus email and age confirmation"]
    Verify["Validate the campus and verify the emailed code or link"]
    Signin["Rate-limited sign-in with Argon2id password check"]
    Session["Issue signed tokens and scoped HttpOnly cookies"]
    Request["Protected request"]
    Check["Validate token, session revocation and account state"]
    Authorize["Enforce campus, visibility and resource permissions"]
    Register --> Verify --> Signin --> Session --> Request --> Check --> Authorize
```

The SPA keeps API tokens in memory and restores the session through the scoped cookie endpoint. It persists the theme preference. Cookie session endpoints check request origins and reject cross-site requests.

## Real-time messaging

```mermaid
sequenceDiagram
    participant A as Sender
    participant API as FastAPI
    participant DB as SQLite
    participant WS as WebSocket manager
    participant B as Recipient
    B->>WS: Open socket with origin and session cookie
    WS->>DB: Validate active verified session
    A->>API: Send, edit, react, or withdraw over authenticated HTTP
    API->>DB: Check match and blocking, apply serialized change
    API->>WS: Notify participants after commit
    WS-->>B: Send content-free invalidation to an authorized socket
    B->>API: Reload authorized history or message page
```

The in-process WebSocket manager also sends typing events and notification updates, and rechecks account and session validity. Reconnecting reloads authorized message data. A withdrawal or participant-only deletion clears affected reply and search caches before refresh. The initial topology uses a single backend worker. Campus activity conversations use separate endpoint and storage paths. Anonymous Blind Match keeps its text-only transport until mutual reveal creates a romantic match.

## Matching and discovery

```mermaid
flowchart TD
    Viewer["Verified viewer and collection"]
    Pool["Bounded campus candidate query"]
    Rules["Check account eligibility, blocks, visibility and dealbreakers"]
    Rank["Rank eligible profiles by compatible intent, interests, music and rotation"]
    Result["Return permitted profile details and shared reasons"]
    Action["Recheck eligibility for each like, note or pass"]
    Match["Create a romantic match when both students like each other"]
    Viewer --> Pool --> Rules --> Rank --> Result --> Action
    Action -->|"Mutual like"| Match
```

Most Compatible keeps a daily campus-local choice. Weekly Pick uses an independent schedule. Explanations use disclosed traits. Study Buddy and event partner discovery use separate opt-in rules.

## Protected media

```mermaid
flowchart TD
    Request["Request a photo, voice prompt, voice message, or evidence"]
    Auth["Authenticate with scoped media cookie or bearer token"]
    Rights{"Authorized current participant, profile viewer, or reviewer?"}
    File["Load authorized photo from disk or voice from SQLite"]
    Deny["Deny the request"]
    Result["Return private, no-store response"]
    Request --> Auth --> Rights
    Rights -->|"Yes"| File --> Result
    Rights -->|"No"| Deny
```

The media router rechecks visibility on each request. Reviews require a campus-scoped moderation context. Nginx forwards protected routes to FastAPI. [Security and privacy controls](SECURITY.md)
