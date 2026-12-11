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

Release availability is resolved from the global and campus override rows and the feature dependency graph. The audited administrator control plane uses the same database as feature requests. App routes and navigation read the effective flags for the authenticated campus. WebSocket refreshes carry no feature content. See the [launch strategy](PHASE_2N_LAUNCH_STRATEGY.md).

Verification and recovery share a storage table with separate token namespaces. The API filters each action by purpose and atomically consumes a pending code. In Compose, Nginx runs as an unprivileged user on internal ports 8080 and 8443, while the API runs as a separate unprivileged user on the private project network. [Container verification](PHASE_2M10_RELEASE_CANDIDATE.md#container-runtime-and-data)

The signed-in shell owns the five primary navigation destinations. Discovery links to campus experiences, while conversation and match context opens shared games, playlists and date plans. Existing URLs remain direct entry points. The landing account form and experience routes use separate JavaScript chunks. The service worker requests navigation HTML from the network and falls back to a public offline document.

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

## Conversation games

The Games hub reads scoped game cards and participant views from authenticated HTTP. The game service uses the existing match or Campus conversation check before every read and action. SQLite serializes game creation, submissions, reveals and closing operations. Unique live keys prevent overlapping invitations for the same game and conversation. Per-player action UUIDs let the client safely retry a request. Invitation role, turn, submitted fields, deadlines and plan revisions are validated server-side.

```mermaid
stateDiagram-v2
    [*] --> Pending: Invite
    Pending --> Accepted: Invitee accepts
    Pending --> Declined: Invitee declines
    Pending --> Withdrawn: Inviter withdraws
    Accepted --> Active: Either player starts
    Active --> Ready: Required answers are saved
    Ready --> Active: Reveal another round or refine a date
    Ready --> Completed: Reveal final results
    Active --> Completed: Agree on a plan or finish planning
    Accepted --> Cancelled: Leave
    Active --> Cancelled: Leave
    Ready --> Cancelled: Leave
    Pending --> Expired: Invitation expires
    Accepted --> Expired: Session expires
    Active --> Expired: Session expires
    Ready --> Expired: Session expires
    Completed --> Pending: Replay creates a new invitation
```

Every game keeps its own content snapshot. Survey answers and Build a Date choices stay private until both players finish and one chooses Reveal. The guessing games expose only the statements or category and options needed for the current turn. A custom favourite is revealed after the author reviews the guess. The server sends `games_changed` or `game_access_changed` after commit with empty payloads. The latter clears cached game views on revocation. Reconnects reload authorized state. Game cards and notifications stay separate from message search and previews.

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

## Double Dates

```mermaid
flowchart TD
    Code["One-time friend code and separate acceptance"]
    Pair["Two-person pair with one seat per user"]
    Revision["Both friends approve the shared profile revision"]
    Browse["Bounded campus feed checks all four accounts and cross-pair preferences"]
    Interest["Each pair completes two approvals"]
    Review["Reciprocal interest pins the two profile revisions and four participants"]
    Group["Fourth confirmation opens the private group in the same transaction"]
    Content["Group chat, Vibe Check and date plans"]
    Close["Neutral closure and revocation"]
    Code --> Pair --> Revision --> Browse --> Interest --> Review --> Group --> Content
    Review -->|"Decline, expiry or invalidation"| Close
    Group -->|"Leave, block or loss of access"| Close
```

The SQLite write reservation and unique pair seats serialize invite acceptance. Pair approvals and interest decisions are separate from group confirmations. A unique active group key covers the canonical pair combination. Group membership has exactly four fixed seats, created together for review. Active group messages, media and activities use this roster and their own tables. Romantic and Campus Hub messaging retain separate scopes.

Group Vibe Check stores independent submissions against a question snapshot. The fourth submission and reveal share a transaction. The planner stores personal choices separately from shared plan revisions and their approvals. The API returns the viewer’s own pending decisions. Real-time updates send content-free invalidation hints to existing session-checked sockets. Participants fetch the state they can see over authenticated HTTP.

## Protected media

```mermaid
flowchart TD
    Request["Request a profile photo, voice prompt, voice message, Moment photo, or evidence"]
    Auth["Authenticate with scoped media cookie or bearer token"]
    Rights{"Authorized current participant, profile viewer, or reviewer?"}
    File["Load authorized media from disk or SQLite"]
    Deny["Deny the request"]
    Result["Return private, no-store response"]
    Request --> Auth --> Rights
    Rights -->|"Yes"| File --> Result
    Rights -->|"No"| Deny
```

The media router rechecks visibility on each request. Reviews require a campus-scoped moderation context. Nginx forwards protected routes to FastAPI. [Security and privacy controls](SECURITY.md)

## Campus Moments

```mermaid
flowchart LR
    UI["Discovery preview and Moments hub"]
    Compose["Composer and audience consent"]
    Write["Validate, rate-limit and publish in one SQLite transaction"]
    Gate["Live campus, audience, visibility and expiry checks"]
    Store["Posts, grants, interactions and private WebP bytes in SQLite"]
    Media["Session-scoped photo and avatar requests"]
    Chat["Authorized references in existing one-to-one chats"]
    Inbox["Generic in-app updates"]
    Realtime["Content-free WebSocket invalidation"]
    Retention["Hourly expiry and evidence cleanup"]
    Compose --> Write --> Store
    UI --> Gate
    Media --> Gate
    Chat --> Gate
    Inbox --> Gate
    Gate --> Store
    Write --> Realtime --> UI
    Retention --> Store
    Retention --> Realtime
```

Matches are the default audience. A selected grant stores the exact romantic match or accepted Campus Hub connection that permits access. Campus audience checks mutual Discovery rules for peers without an eligible connection. Reads use bounded pages and batched relationship, audience and interaction queries. Poll tallies run on detail reads and count eligible voters in batches. The user receives only their own choice and authorized aggregates. Storage and cache invalidation keep the post lifetime independent of ordinary chat history. [Phase 2M.7 implementation](PHASE_2M_PROGRESS.md#2m7-campus-moments)

## Music and date experiences

```mermaid
flowchart LR
    Hubs["Music and date hubs"]
    Chat["Existing conversation"]
    Gate["Verify live one-to-one scope"]
    Disclosure["Disclosed profile music"]
    Games["Two-person games and plan revisions"]
    Data["Playlists, shared ideas and authors' reflections"]
    Relay["Authorized WebSocket invalidation"]
    Link["Canonical HTTPS track or album link"]
    Browser["Provider site opens after user action"]
    Hubs --> Gate
    Chat --> Gate
    Gate --> Disclosure
    Gate --> Games
    Gate --> Data
    Games --> Relay
    Data --> Relay
    Relay --> Hubs
    Relay --> Chat
    Data --> Link
    Link --> Browser
```

Shared hubs use the current romantic match. Accepted Campus Hub conversations allow standalone track metadata under the existing connection policy. Pass the Aux and Date Roulette reuse game invitations, submissions, snapshots and idempotent operations. Plan approvals are tied to a revision. SQLite stores playlists, contributions, bucket choices and notes. Chat cards only resolve a shared playlist or exchange while its conversation and source remain eligible. Reflection notes are projected only for their author. [Phase 2M.8 implementation](PHASE_2M_PROGRESS.md#2m8-music-and-date-experiences)
