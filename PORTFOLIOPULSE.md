
# PortfolioPulse

### A privacy-conscious analytics platform for my personal portfolio

## How it started

I originally built my personal portfolio during my senior year of undergraduate studies using HTML, CSS and JavaScript. It was a fairly simple frontend, and admittedly, not everything worked the way it was supposed to.

Over time, as I worked on more projects and completed my Master's in Data Science, my portfolio evolved along with me. However, there was one thing I was always curious about: how were people actually interacting with it?

Were visitors exploring my projects? Were they downloading my resume? Which projects attracted the most attention? Were people finding my portfolio through LinkedIn, GitHub or other sources?

Instead of integrating an existing analytics service, I decided to build one myself.

What started with fixing a dark mode toggle eventually turned into PortfolioPulse, a full-stack analytics application with a cloud-hosted backend, a PostgreSQL database and a private analytics dashboard.

This project gave me an opportunity to explore backend engineering, database management, application security, automated testing and cloud deployment beyond my usual work in AI and machine learning.

---

## What is PortfolioPulse?

PortfolioPulse is a custom analytics platform that helps me understand how visitors engage with my professional portfolio while collecting only limited information about their browsing activity.

The portfolio remains a lightweight, static website. Analytics are handled independently by a backend service, and the collected data can be viewed through a password-protected dashboard.

**Live portfolio:**
[saeedesai.github.io/personal-portfolio-saee](https://saeedesai.github.io/personal-portfolio-saee/)

The analytics dashboard is restricted to authenticated administrator access.

---

## Features

### Traffic and visitor analytics

- Total page views and approximate browsing sessions
- Daily traffic trends
- Referral source attribution
- UTM campaign tracking
- Estimated device categories
- Date-based filtering for the last 24 hours, 7 days, 30 days and 90 days

### Portfolio engagement

- Resume link clicks
- Individual project interactions
- GitHub profile clicks
- Research publication interactions
- LinkedIn and email link clicks
- Scroll depth milestones
- Estimated active viewing duration
- Session-based engagement rate

### Private analytics dashboard

- Interactive charts and summary metrics
- Project performance rankings
- Publication engagement statistics
- Campaign performance breakdown
- Manual refresh
- CSV export
- Administrator authentication and session management

### Managed outreach campaigns

- Dedicated portfolio links for job applications, recruiter outreach,
  referrals and professional networking
- Cryptographically generated opaque campaign identifiers
- Private company, role and sharing-channel labels
- Campaign-specific page views, sessions and link interactions
- Distinct-session resume conversion metrics
- One-click campaign link copying
- Active and archived campaign filters
- Paginated campaign listings
- Campaign archiving that preserves recorded engagement
- Responsive campaign management interface

Campaign metadata is accessible only through the authenticated
administrator workspace. Shared portfolio links do not contain
company names or job titles.

### Session Activity

- Paginated summaries of recorded browsing sessions
- Expandable chronological interaction timelines
- Estimated active viewing duration
- Page-view, resume-click and project-click counts
- Recorded referral sources and device categories
- Single-campaign, mixed and unattributed activity filters
- Event-level campaign attribution, including archived campaigns
- Consolidated active-duration reports
- Consistent date windows across summaries and timelines
- Responsive lavender-themed administrator interface

Session Activity uses existing analytics records rather than
introducing additional visitor tracking.

Session identifiers represent temporary browser identifiers,
not verified individuals. Recorded activity does not establish
recruiter identity, hiring interest or real-time presence.

### Visitor privacy

- No analytics tracking cookies
- No browser fingerprinting
- No persistent analytics visitor identifiers
- Temporary session identifiers
- Browser privacy preference support
- Visitor-controlled analytics opt-out
- A 90-day analytics data retention policy

---

## System Architecture

One of my main goals was to extend my existing portfolio without turning it into a completely different application.

The frontend, backend and database are therefore deployed separately.

```mermaid
flowchart TD
    A[Visitor] --> B[Personal Portfolio - GitHub Pages]
    B --> C[JavaScript Analytics Collector]
    C -->|Privacy-filtered HTTPS requests| D[FastAPI Backend - Render]
    D --> E[Validation and Rate Limiting]
    E --> F[(PostgreSQL - Neon)]

    G[Administrator] --> H[Authenticated Dashboard]
    H --> D
    D -->|Analytics queries| F
    F -->|Aggregated results| D
    D --> H
    H --> I[Charts and CSV Export]
```

When someone visits my portfolio, the JavaScript analytics collector sends small event payloads to the backend.

The backend validates these events before storing them in PostgreSQL. The dashboard then retrieves aggregated information through authenticated API endpoints.

Analytics requests run independently of the main portfolio functionality. If the analytics service is unavailable, the portfolio remains usable.

---

## Technology Stack

| Component | Technology |
|---|---|
| Portfolio frontend | HTML, CSS, JavaScript |
| Analytics backend | Python, FastAPI |
| Database | PostgreSQL 17 (local and CI), PostgreSQL 18.7 (production at the Phase 2.1 release) |
| Database integration | SQLAlchemy |
| Database migrations | Alembic |
| Request validation | Pydantic |
| Password hashing | Argon2 |
| Dashboard visualizations | Chart.js |
| Containerization | Docker |
| Local database environment | Docker Compose |
| Automated testing | pytest, FastAPI TestClient, Node.js built-in test runner |
| Continuous integration | GitHub Actions |
| Frontend hosting | GitHub Pages |
| Backend hosting | Render |
| Cloud database | Neon |

---

## How Analytics Are Collected

Rather than collecting everything a visitor does, I defined a specific set of events that are relevant to understanding engagement with my portfolio.

| Event | Purpose |
|---|---|
| `page_view` | Records a portfolio page load |
| `resume_click` | Records a resume link interaction |
| `github_click` | Records a GitHub profile interaction |
| `project_click` | Records an interaction with a particular project |
| `publication_click` | Records a research publication interaction |
| `contact_click` | Records an email or LinkedIn link interaction |
| `scroll_depth` | Records scrolling milestones |
| `active_duration` | Records estimated active viewing time |

Each event belongs to a temporary browsing session represented by a randomly generated UUID.

The session identifier is stored in the browser's session storage rather than using a persistent identifier that follows a visitor across websites.

### Understanding the metrics

**Page views:** The number of successfully recorded page view events. Refreshing the portfolio can generate another page view.

**Sessions:** The number of distinct temporary session identifiers recorded during the selected time period. This is an approximation of browsing sessions, not a count of unique people.

**Engagement rate:** The percentage of recorded sessions that include at least one tracked link interaction.

**Active viewing duration:** An estimate based on whether the portfolio is visible, focused and has received recent interaction.

**Scroll depth:** The percentage of recorded sessions that reach the 25%, 50%, 75% and 100% scrolling milestones.


**UTM attribution:** Traffic categorized using approved UTM parameters.
Unrecognized values are grouped under `other`.

**Managed campaign attribution:** Events associated with an active
campaign through an opaque identifier included in a shared portfolio
URL. Attribution is resolved by the backend rather than trusting
client-supplied campaign metadata.

**Campaign sessions:** The number of distinct temporary session
identifiers associated with a particular campaign during the selected
time range. A browsing session may contribute to multiple campaigns
if different campaign links are opened.

**Resume conversion:** The percentage of attributed sessions containing
at least one recorded resume click.

Resume conversion is calculated as:

`Distinct attributed sessions with resume clicks / Distinct attributed sessions × 100`

Multiple resume clicks within one session increase the raw click count
but do not increase the conversion numerator beyond one.

When no attributed sessions exist, the dashboard displays an unavailable
conversion value rather than presenting a measured zero-percent rate.

Campaign attribution is scoped to the loaded portfolio document.
Opening an ordinary portfolio URL does not inherit a previously visited
campaign identifier.

These metrics are intended to provide useful insights rather than perfectly measure every visitor or interaction.

---

## Database Design

PostgreSQL is used to store analytics events, administrator sessions,
login attempts and managed campaigns.

I chose a relational database because the analytics events follow a consistent structure and the dashboard requires filtering, grouping, counting and aggregation across different time periods.

The database currently consists of four main tables.

### `analytics_events`

Stores information associated with recorded portfolio events, including:

- Temporary session identifier
- Event type and target
- Page path
- Categorized referral domain
- Approved campaign parameters
- Estimated device category
- Scroll depth
- Estimated active duration
- Event timestamp
- Optional managed campaign association

### `admin_sessions`

Stores hashed administrator session tokens and their expiration timestamps.

### `login_attempts`

Stores timestamps of authentication attempts used by the login rate limiter.


### `campaigns`

Stores administrator-created outreach campaigns, including:

- Internal UUID primary key
- Unique opaque public campaign identifier
- Private company or organization label
- Private role or purpose label
- Sharing channel
- Creation timestamp
- Optional archive timestamp

Analytics events reference campaigns through a nullable foreign key.
Existing events without managed campaign associations remain valid.

A composite index on campaign association and event timestamp supports
campaign-specific analytics queries.

Archiving a campaign prevents future event attribution while preserving
its existing event associations, subject to the analytics retention policy.

The campaign migration was verified locally through an upgrade,
downgrade and subsequent upgrade cycle, including preservation of
a synthetic pre-existing analytics record.

The production migration from revision `cd6783227cf3` to
`e8b4c2d91a60` was subsequently completed using an additive,
transactional schema change.

Before the migration, a private PostgreSQL backup was created and
successfully restored into an isolated PostgreSQL 18.7 container.

The migration preserved all 46 pre-existing analytics events and
their five distinct session identifiers. SHA-256 fingerprints
confirmed that historical analytics records remained unchanged,
excluding the newly introduced nullable campaign association.

The existing backend was also verified against the upgraded schema
before deploying the Campaign Manager backend.


Database indexes support frequently used analytics queries, while Alembic manages database schema changes through versioned migrations.

This was also my first experience using Alembic to manage the evolution of an application's database schema instead of manually modifying tables during development.

---

### Session Activity query design

Phase 2.2 derives session summaries and timelines from the
existing analytics event and campaign tables.

No new tables, columns, migrations or public collector changes
are required for this feature.

The authenticated read-only endpoints are:

| Endpoint | Purpose |
|---|---|
| `GET /analytics/sessions` | Paginated session summaries |
| `GET /analytics/sessions/{session_id}` | Paginated recorded activity timeline |

Both endpoints accept a date range and an optional timezone-aware
`as_of` timestamp. The frontend reuses the reference timestamp
when filtering, paginating and expanding session details.

The selected window is inclusive of its start and end timestamps.
Refreshing or changing the date range establishes a new window.

PostgreSQL performs session-level aggregation, including event
counts, distinct campaign associations and estimated active time.

Sessions are ordered by the most recent recorded event, with
session UUID as a deterministic tie-breaker. Individual events
are ordered by server-recorded timestamp and database event ID.

The existing session identifier and timestamp indexes support
these queries.

Periodic active-duration events contribute to summary metrics
but are excluded from the chronological interaction list.
The number of consolidated reports remains available.

Managed campaign associations are classified within the
selected date window:

- Single campaign: exactly one associated campaign and no
  unattributed events.
- Mixed: multiple associated campaigns, or a combination of
  attributed and unattributed activity.
- Unattributed: no managed campaign associations.

Historical associations to archived campaigns remain visible
while the corresponding analytics records are retained.

---

## Security and Privacy

Security was particularly important to me because my portfolio is publicly accessible, while the analytics data is intended to remain private.

I wanted to understand not only how to collect and display information, but also how to control access to it.

### Administrator authentication

The dashboard uses password-based authentication with Argon2 password hashing.

After successful authentication, the backend generates a random session token and stores only its hash in the database.

Administrator sessions use:

- HTTP-only cookies
- Secure cookies in production
- SameSite protection
- Session expiration
- Server-side session validation
- Session revocation on logout


All analytics read endpoints, CSV exports and managed campaign
management endpoints require administrator authentication.

Campaign creation and archiving additionally require validation of
the request origin.


### API protection

The backend includes several safeguards:

- Request body size limits
- Event schema validation
- Approved event types and targets
- Origin validation and CORS configuration
- Global and per-session event rate limiting
- Database-backed login rate limiting
- Security-related HTTP headers
- Restricted API documentation in production

These measures provide multiple layers of protection, although they are not intended to replace dedicated bot protection or a professional security audit.

### Database access

The production application connects to PostgreSQL using a restricted database role rather than the database owner account.

Database migrations are performed separately using the appropriate administrative credentials.

The Campaign Manager release extends the restricted production
database role with only the permissions required for campaign
creation, retrieval, attribution and archival.

The application role can select and insert campaign records,
but its update permission is limited to the `archived_at` column.
It cannot delete campaigns, truncate the campaign table or modify
the database schema.

These permissions were verified using the actual production
application role in a transaction that was rolled back after testing.

Environment variables containing passwords, database connection strings and other sensitive configuration are excluded from version control.

### Visitor privacy

I deliberately avoided collecting information that was unnecessary for my use case.

PortfolioPulse does not explicitly collect visitor names, email addresses, exact locations, browser fingerprints or persistent visitor identifiers.


Referral domains and legacy UTM parameters are filtered on both the
frontend and backend. Unrecognized UTM values are categorized as
`other`.

Managed campaigns use randomly generated identifiers with 256 bits
of randomness, encoded as URL-safe tokens with a `pp_` prefix.

The public collector validates the token format before transmission.
The backend independently validates the format and resolves the token
against active campaigns.

Missing, malformed, unknown and archived campaign identifiers do not
prevent otherwise valid analytics events from being recorded.
Such events remain unattributed to managed campaigns.

Campaign identifiers are not persisted in browser storage.
The analytics event table stores an internal campaign association
rather than the public token.

Campaign identifiers are shareable attribution labels, not
authentication credentials. Anyone with a campaign link may use
or redistribute it.

Private campaign metadata is rendered as text in the administrator
dashboard rather than interpreted as HTML.

Visitors can disable analytics through the Privacy & Analytics section of the portfolio. The collector also respects supported Do Not Track and Global Privacy Control signals.

The opt-out preference is checked before outgoing analytics requests, including requests from already-open browser tabs.

Opting out stops future collection but does not automatically delete previously recorded events.

The analytics collector does not explicitly store visitor IP addresses, although hosting providers may process standard network information as part of delivering their services.

### Session Activity access and privacy

Session Activity reuses the existing administrator authentication,
private analytics response headers and database read permissions.

Session API responses use `Cache-Control: no-store`.

The browser uses session UUIDs internally to retrieve details,
but does not display them as visitor identifiers.

Campaign metadata and recorded event labels are rendered as text
rather than inserted as executable HTML.

The feature does not collect names, email addresses, additional
device information, persistent analytics identifiers or IP-based
visitor profiles.

No additional tracking requests are introduced.

### Data retention

Analytics records are subject to a 90-day retention policy.

The application includes a cleanup routine that removes old analytics events, expired administrator sessions and outdated login attempts.

Automatic cleanup is triggered by application traffic and is designed to run at most once per 24-hour interval within a running process. Therefore, deletion is not guaranteed to occur exactly at the 90-day boundary.

The 90-day retention policy applies to recorded analytics events.
Campaign definitions and archived campaign metadata are not currently
automatically deleted by this policy. Consequently, historical
campaign metrics may decrease as older events expire.


---

## Repository and Deployment Structure

Since my existing portfolio was already publicly accessible, I wanted to avoid disrupting it while developing PortfolioPulse.

The repository uses separate branches for the public frontend and the backend implementation.

| Branch | Purpose |
|---|---|
| `main` | Public portfolio deployed through GitHub Pages |
| `feature/portfoliopulse-analytics` | Complete PortfolioPulse application, backend, migrations, tests and CI |

Frontend releases are reviewed separately before being merged into `main`.

The backend is deployed independently from the analytics development branch.

This allows me to make backend improvements without unnecessarily modifying or redeploying my public portfolio.

### Production infrastructure

| Service | Responsibility |
|---|---|
| GitHub Pages | Hosts the public portfolio |
| Render | Hosts the containerized FastAPI backend and private dashboard |
| Neon | Hosts the PostgreSQL database |
| GitHub Actions | Runs automated tests |

The initial version was developed and deployed using free-tier services, with no hosting expenditure at the time of release.

### Phase 2.1 production release record

Campaign Manager was deployed using a staged release process that
separated database migration, backend deployment and publication
of the public analytics collector.

| Release component | Verified revision |
|---|---|
| Previous production database schema | `cd6783227cf3` |
| Campaign Manager database schema | `e8b4c2d91a60` |
| Previous backend rollback commit | `dc96678` |
| Initial Campaign Manager backend release | `2b129f0` |
| Dashboard cache invalidation hotfix | `4d12ccd` |
| Public collector release commit | `7512614` |
| Public frontend merge commit | `369f5d2` |
| Public frontend pull request | #4 |
| Versioned dashboard and collector assets | `2.1.1` |

Only the verified analytics collector and its script reference
were transferred to the public frontend release branch.

The complete backend development branch was not merged into
the public portfolio branch.

Production verification included exact content comparisons
between deployed assets and their corresponding Git revisions.

The published collector's SHA-256 fingerprint was:

`d41b33d17b5cb6b01ff935af16f54669f514c063a32be31bcc269658494fb674`

### Recovery and rollback considerations

The production database backup was independently restored and
checked before applying the campaign migration.

The migration is additive, and the previous backend was verified
against the upgraded database schema before the new backend
was deployed.

If a frontend rollback becomes necessary, the selective frontend
release can be reverted without reverting unrelated portfolio
changes.

Backend rollback must account for compatibility with clients
that may still be running the newer cached collector.

The additive database schema should not be downgraded automatically
during an application rollback, because doing so could discard
campaign definitions and historical associations.

Database recovery requires an explicit assessment of data loss,
incoming analytics traffic and available backup recovery points.

Private database backups and connection credentials are excluded
from the public repository.

### Engineering incidents resolved during rollout

| Incident | Resolution |
|---|---|
| J17: PostgreSQL backup tool incompatibility | Used PostgreSQL 18-compatible backup and restoration tools |
| J18: Missing trusted certificate bundle in backup environment | Installed trusted certificates and verified TLS connections |
| J19: Migration verification script misinterpreted successful transaction output | Independently verified committed schema, permissions and preserved data |
| J20: Stale dashboard stylesheet in browser cache | Added versioned asset URLs and cache revalidation |
| J21: dotenv discovery failure during stdin execution | Specified the local `.env` path explicitly |
| J22: Local administrator login origin mismatch | Used the configured `localhost` origin without weakening authentication checks |

The production rollout preserved existing analytics records and
continued using the existing free-tier infrastructure.

---

## Running PortfolioPulse Locally

### Prerequisites

- Python 3.12
- Git
- Docker and Docker Compose
- Node.js 22 (for JavaScript syntax checks and collector tests)

### 1. Clone the repository

```bash
git clone https://github.com/SaeeDesai/personal-portfolio-saee.git
cd personal-portfolio-saee

git switch feature/portfoliopulse-analytics
```

### 2. Create a Python virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -r backend/requirements.txt
```

### 3. Configure the environment

```bash
cp .env.example .env
```

Update `.env` with your own local database credentials and administrator configuration.

The application uses the following environment variables:

| Variable | Purpose |
|---|---|
| `APP_ENV` | Development or production environment |
| `POSTGRES_USER` | Local PostgreSQL username |
| `POSTGRES_PASSWORD` | Local PostgreSQL password |
| `POSTGRES_DB` | Local database name |
| `DATABASE_URL` | Application database connection |
| `TEST_DATABASE_URL` | Separate test database connection |
| `ADMIN_USERNAME` | Administrator username |
| `ADMIN_PASSWORD_HASH` | Argon2 password hash |
| `DASHBOARD_ORIGIN` | Approved dashboard origin |

Generate a password hash locally:

```bash
python -c "from argon2 import PasswordHasher; from getpass import getpass; print(PasswordHasher().hash(getpass('Administrator password: ')))"
```

Copy the generated hash into `ADMIN_PASSWORD_HASH` in your `.env` file. Quote the hash value to preserve its special characters.

Never commit your actual `.env` file or production credentials.

### 4. Start PostgreSQL

```bash
docker compose up -d
```

The local PostgreSQL service is exposed on port `5433`.

Apply the database migrations:

```bash
python -m alembic upgrade head
```

### 5. Start the FastAPI backend

```bash
python -m uvicorn backend.main:app --reload --port 8001
```

### 6. Start the portfolio frontend

In a separate terminal:

```bash
python scripts/serve_frontend.py
```

The local frontend server binds exclusively to `127.0.0.1`
and serves only explicitly approved public portfolio files.

It rejects unapproved paths, directory listings, path traversal,
encoded traversal and symlink escapes covered by its regression tests.

Serving the repository root directly with Python's default HTTP
server is intentionally avoided because Git ignore rules do not
control HTTP file accessibility.

When adding a new public frontend asset, update the allowlist in
`scripts/serve_frontend.py` and rerun the security regression tests.

The local application is now accessible at:

| Component | URL |
|---|---|
| Portfolio | http://localhost:8000 |
| Backend health endpoint | http://localhost:8001/health |
| Administrator dashboard | http://localhost:8001/dashboard |
| Development API documentation | http://localhost:8001/docs |

The analytics collector automatically selects the local or production backend depending on where the portfolio is running.

Use `http://localhost:8001` consistently when accessing the local
administrator dashboard with the default configuration.

Authentication requests must originate from the exact origin
configured in `DASHBOARD_ORIGIN`. Although `localhost` and
`127.0.0.1` refer to the local machine, browsers treat them as
different origins.

A mismatched origin is intentionally rejected with HTTP 403.
This protection should not be disabled to resolve local login
configuration issues.

---

## Testing

Testing became an important part of this project, particularly once I started working with authentication, database persistence and production deployment.

PortfolioPulse includes tests covering:

- Valid and invalid analytics events
- Request validation
- Database persistence
- Referral and campaign filtering
- Dashboard authentication
- Session expiration and logout
- Unauthorized analytics access
- CSV export authorization
- Request size limits
- Origin validation
- Event and login rate limiting
- Security headers
- Retention cleanup scheduling
- Campaign token generation and validation
- Authenticated campaign creation and listing
- Campaign mutation origin validation
- Active and archived campaign filtering
- Campaign pagination
- Campaign attribution and archive behavior
- Distinct-session resume conversion
- Backward compatibility with untagged analytics events
- Local frontend server file-access restrictions
- Browser collector privacy and attribution behavior
- Dashboard asset delivery and cache-control policies
- Public dashboard asset allowlist enforcement
- Versioned stylesheet, JavaScript and favicon references
- Favicon media type and SVG structure
- Cache prevention for login and authenticated dashboard HTML


### Setting up the test database

The integration tests use a separate PostgreSQL database named `portfoliopulse_test`.

With the default local PostgreSQL username:

```bash
docker compose exec postgres psql \
  -U portfoliopulse \
  -d portfoliopulse \
  -c "CREATE DATABASE portfoliopulse_test;"
```

Make sure `TEST_DATABASE_URL` in `.env` points to this database.

Apply the migrations to the test database:

```bash
python - <<'PY'
import os
from dotenv import load_dotenv
from alembic import command
from alembic.config import Config

load_dotenv(dotenv_path=".env")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

command.upgrade(Config("alembic.ini"), "head")
PY
```

Run the backend test suite:

```bash
python -m pytest backend/tests -q
```

Run the local frontend server security regression tests:

```bash
python -m pytest scripts/test_serve_frontend.py -q
```

The frontend server tests use temporary synthetic files and
an isolated loopback HTTP server. They do not require a database
connection or access to actual environment credentials.

At the Phase 2 local security checkpoint, all 49 automated
frontend server tests and 18 manual HTTP verification checks passed.


JavaScript syntax checks can be performed using:

```bash
node --check analytics.js
node --check script.js
node --check backend/dashboard/dashboard.js
node --check backend/dashboard/campaigns.js
```

Run the automated analytics collector tests:

```bash
node --test scripts/test_analytics.cjs
```

The collector tests use Node.js's built-in test runner and virtual
machine module to execute the actual analytics collector against
simulated browser APIs, storage, event listeners, timers and network
requests.

No external JavaScript testing dependencies are required.
The simulated network requests do not contact the production backend.

These tests complement manual browser testing rather than replace
full browser automation.

At the completion of Phase 1, all **63 automated backend tests** passed locally and the GitHub Actions CI workflow completed successfully.

### Phase 2.1 campaign management verification

The Campaign Manager implementation underwent local regression
testing, controlled production deployment and manual end-to-end
acceptance testing.

The final local regression checkpoint included 217 passing
automated tests.

| Test suite | Passing tests |
|---|---:|
| Original backend regression suite | 63 |
| Campaign schema validation | 28 |
| Campaign API integration | 30 |
| Local frontend server security | 49 |
| JavaScript analytics collector | 33 |
| Dashboard asset regression tests | 14 |
| Total | 217 |

The combined Python regression suite contained 184 tests and
completed in 29.18 seconds.

The JavaScript collector suite contained 33 tests and completed
in approximately 92 milliseconds using Node.js 22.14.0.

These timings reflect the local development environment and are
not production performance benchmarks.

Local browser verification covered campaign creation, link copying,
archive behavior, responsive layout, workspace navigation, CSV
export, campaign attribution, analytics opt-out, legacy UTM
compatibility and literal text rendering of campaign labels.

### Production campaign acceptance

The production release passed all 41 planned manual functional
acceptance checks.

| Acceptance category | Passed |
|---|---:|
| Campaign creation and attribution | 10/10 |
| Campaign isolation and untagged activity | 10/10 |
| Privacy and token validation | 10/10 |
| Campaign archival | 11/11 |
| Total | 41/41 |

Testing verified that:

- Campaign links contain opaque identifiers rather than private
  company or role labels.
- Page views, resume clicks and project clicks are attributed
  to the appropriate active campaign.
- Navigating between campaign links within the same browser tab
  does not cause attribution leakage.
- Ordinary portfolio visits do not inherit campaign attribution.
- Opted-out visitors do not generate analytics requests.
- Malformed, unknown and duplicate campaign parameters do not
  disrupt ordinary portfolio functionality.
- Archived campaign links remain usable without receiving new
  campaign-attributed events.
- Historical campaign engagement remains available after archival,
  subject to event retention.

Production acceptance used two explicitly labeled synthetic
campaigns. Both were archived after testing.

Synthetic test events remain part of historical general analytics
until removed by the existing retention policy.

### Dashboard asset regression coverage

During production rollout, a browser reused an outdated dashboard
stylesheet, causing Campaign Manager to appear without its intended
feature styling.

The issue was resolved by versioning dashboard stylesheet and
JavaScript URLs and requiring cache revalidation for public
dashboard assets.

Login and authenticated dashboard HTML retain their no-store
cache policy.

The cache fix was verified against deployed asset contents,
HTTP response headers and normal browser refresh behavior.

Fourteen permanent automated tests now protect asset delivery,
cache policies, HTML asset references, favicon validity and
allowlist enforcement.

These tests verify the server-side asset contract but do not
constitute comprehensive browser cache automation.

The PortfolioPulse SVG favicon and existing dashboard functionality
also passed all seven final local visual acceptance checks.

---

### Phase 2.2 Session Activity verification

The local Session Activity regression checkpoint passed all
255 automated tests.

| Test suite | Passing tests |
|---|---:|
| Original backend regression suite | 63 |
| Campaign schema validation | 28 |
| Campaign API integration | 30 |
| Local frontend server security | 49 |
| JavaScript analytics collector | 33 |
| Dashboard asset regression tests | 15 |
| Session Activity API integration | 37 |
| Total | 255 |

The combined Python suite contained 222 passing tests.

At the frontend integration checkpoint, the Python suite
completed in 30.40 seconds and the JavaScript collector suite
completed in approximately 91 milliseconds.

These are local test execution times, not production
performance benchmarks.

Session Activity API tests exercise the PostgreSQL test database
using isolated transactions that are rolled back after testing.

Coverage includes:

- Administrator authentication and invalid credentials
- Private no-store response headers
- Session aggregation and duration consolidation
- Single-campaign, mixed and unattributed classification
- Consistent summary and timeline date windows
- Deterministic event ordering
- Session and timeline pagination
- Archived campaign associations
- Response field restrictions
- Invalid parameters and missing sessions
- Duration-only sessions and empty lists

Local browser acceptance covered workspace navigation, responsive
layout, attribution filters, expandable timelines, date changes,
refresh behavior, existing dashboard functionality and rapid
filter changes.

Additional frontend edge cases were verified using temporary,
synthetic API responses in the local browser.

These checks covered session pagination, timeline pagination,
literal rendering of HTML-like campaign metadata, empty session
lists and duration-only timelines.

The temporary browser test harness was removed after testing
and did not insert records into PostgreSQL.

These simulated responses test frontend behavior independently
of the database-backed API integration tests.

The final local interface also received text-label improvements,
readable date headings and responsive workspace spacing.

### Phase 2.2 engineering incidents

| Incident | Resolution |
|---|---|
| J23: Existing Campaign Manager routes returned HTTP 404 after a router registration was accidentally replaced | Restored the Campaign Manager registration alongside the new Session Activity router; all regression tests passed |
| J24: Toolbar and hero spacing collapsed when the Overview status element was hidden | Added explicit responsive workspace margins |

Both incidents occurred during local development and were
resolved before the production release.

---

## Continuous Integration

GitHub Actions automatically runs the backend CI workflow whenever changes are pushed to the analytics development branch.

Each workflow run:

1. Starts an isolated PostgreSQL service.
2. Installs the Python dependencies.
3. Applies Alembic database migrations.
4. Runs the automated backend tests.
5. Runs the local frontend server security regression tests.
6. Configures Node.js 22.
7. Checks the portfolio and dashboard JavaScript syntax.
8. Runs the automated analytics collector tests.

The CI environment uses disposable test credentials and does not require access to the production database.

Production backend deployments remain manual so that I can review changes and test results before releasing them.

---

## Engineering Decisions and Trade-offs

Some of the most valuable parts of this project were the decisions I had to make along the way.

| Decision | Reason |
|---|---|
| Keep the portfolio static | Preserve its simplicity and avoid unnecessary changes to an already accessible website |
| Use a separate backend | Keep analytics processing independent of the frontend |
| Choose PostgreSQL | Support structured event storage and aggregation queries |
| Use server-side administrator sessions | Allow session expiration and explicit revocation |
| Validate data on both frontend and backend | Minimize transmitted data while independently validating incoming requests |
| Avoid persistent visitor identifiers | Prioritize visitor privacy over precise visitor identification |
| Use opaque campaign identifiers | Keep company and role labels out of shared portfolio URLs |
| Scope attribution to the loaded document | Prevent previously visited campaigns from influencing ordinary portfolio visits |
| Resolve campaign associations on the backend | Preserve server-side control over valid and active campaign attribution |
| Archive rather than immediately delete campaigns | Preserve historical event associations within the analytics retention period |
| Calculate conversion using distinct sessions | Prevent repeated resume clicks from inflating session conversion |
| Separate dashboard JavaScript modules | Keep campaign management independent of general analytics rendering |
| Use dependency-free collector tests | Enable repeatable privacy and attribution regression testing without additional frontend dependencies |
| Separate test and production databases | Prevent development and testing from modifying real analytics data |
| Restrict local frontend file serving | Prevent unintended HTTP access to non-public repository files, at the cost of maintaining an explicit public-file allowlist |
| Retain manual production deployment | Maintain control over changes to the live application |
| Use free-tier infrastructure | Keep the project financially sustainable |

Not every decision was about adding more functionality. In several cases, keeping the implementation simple or deliberately collecting less information was the better choice for this project.

---

### Session Activity engineering decisions

Session summaries are calculated in PostgreSQL rather than
retrieving all raw events into the application for aggregation.

The frontend retrieves timelines on demand, avoiding the
initial cost of downloading every session's complete history.

Session lists and timelines have bounded page sizes and offsets.
This implementation uses offset pagination rather than a
cursor-based pagination protocol.

A shared reference timestamp prevents date-window drift between
summary, filter and timeline requests. It does not provide
a transaction-level snapshot across separate API requests.

Pending frontend requests are cancelled when the relevant
workspace or selection changes. Response-version checks also
prevent outdated requests from replacing current results.

The private workspace reuses the existing navigation controller,
authentication system, database access model and hosting
infrastructure.

The changed dashboard assets use version `2.2.0`.
Unchanged favicon and login JavaScript assets retain their
previous versions.

---

## Current Limitations

PortfolioPulse was built for the scale and requirements of a personal portfolio.

Some of its current limitations include:

- Free-tier backend hosting can introduce cold starts, which may cause some analytics events to be delayed or missed.
- Browser privacy settings, extensions and network failures may prevent events from reaching the backend.
- Temporary session identifiers cannot reliably determine the number of unique individuals.
- Device classification is estimated using screen width.
- Active viewing duration and scroll depth are approximate engagement measurements.
- Resume and publication clicks do not confirm that the documents were downloaded or read.
- Campaign attribution does not establish the identity of a visitor.
- Campaign links can be forwarded or opened by people other than their
  intended recipients.
- Recorded campaign interactions do not establish recruitment intent
  or predict hiring outcomes.
- Campaign-specific session counts cannot necessarily be summed to
  obtain the overall number of distinct sessions.
- Campaign metrics reflect successfully recorded events rather than
  every actual portfolio interaction.
- Historical campaign metrics change as analytics events expire.
- Managed campaign definitions do not currently have an automatic
  deletion policy.
- Collector tests simulate browser APIs and do not constitute complete
  cross-browser automation.
- Dashboard asset tests verify HTTP delivery and cache policies but
  do not reproduce every browser caching scenario.
- Dashboard and collector asset versions are maintained explicitly
  and must be updated when their corresponding assets change.
- SVG favicon rendering depends on browser support.
- Synthetic production test activity contributes to general
  historical analytics until the corresponding events expire.
- Concurrent campaign archiving and ingestion have not undergone
  dedicated stress testing.
- Event rate limiting is currently maintained in application memory and is not shared across multiple backend instances.
- Origin validation and rate limiting do not provide complete protection against automated or malicious traffic.
- The global login rate limit can temporarily restrict legitimate administrator access.
- Retention cleanup depends on application activity rather than an independent scheduled service.

The application has undergone automated and manual testing, but it has not undergone an independent security audit.

These limitations are important when interpreting analytics results and considering future improvements.

---

### Session Activity limitations

- Recorded server timestamps may differ from the precise
  chronological order of visitor actions.
- Temporary session identifiers do not identify unique people.
- A session may contain multiple page loads and periods of
  inactivity.
- Estimated active time is derived from reported duration
  increments, not continuous observation.
- Concurrent ingestion, delayed transactions and retention
  cleanup can change results between paginated requests.
- Pagination is bounded, and extremely large activity histories
  may not be completely browsable through the current interface.
- Expanded session campaign metadata is capped at 100 associated
  campaign definitions.
- Session aggregation performance has not been benchmarked
  against large production-scale datasets.
- Manual browser and simulated-response tests do not constitute
  comprehensive frontend automation or an independent security
  audit.

---

## What's Next?

Phase 1 focused on building a functional, privacy-conscious analytics platform and integrating it with my live portfolio.

Phase 2 began with local development security hardening, followed by
managed campaign links for applications, recruiter outreach and
professional networking.

The Campaign Manager has completed its implementation, production
deployment and all 41 planned production functional acceptance checks.

The feature is operational and can be used to create dedicated
portfolio links for professional outreach.

The final Phase 2.1 closeout includes permanent dashboard asset
regression tests, consistent browser branding and release
documentation.

Phase 2.2 introduces session-level engagement summaries and
expandable recorded activity timelines.

Its local implementation, regression testing and browser
acceptance have been completed.

The Session Activity release is designed as a read-only backend
and private dashboard extension, requiring no database migration
or public portfolio collector deployment.

The next planned development milestone is evaluating optional
visitor introductions while preserving visitor privacy and
minimizing unnecessary interaction friction.

Some of the features I would like to explore next include:

- Optional visitor introductions
- Email notifications for selected interactions
- Weekly analytics reports
- Improved monitoring and abuse protection
- More comprehensive frontend testing

Any additional features should preserve the privacy principles that guided the initial implementation.

---

## What I Learned

Coming from a background in data science and machine learning, I wanted to become more comfortable with the engineering that happens around an application, not just the logic inside it.

PortfolioPulse gave me hands-on experience with:

- Building and consuming REST APIs
- Designing a relational database schema
- Managing database migrations
- Implementing authentication and session management
- Thinking about security and privacy during development
- Writing unit and integration tests
- Containerizing an application
- Deploying a backend and database to cloud services
- Setting up continuous integration
- Maintaining separate development and production environments

I used AI-assisted development throughout the project to explore implementation approaches, understand unfamiliar concepts, troubleshoot issues and review code. I also worked through the setup, testing, debugging and deployment process directly.

One of my biggest takeaways was that building a working feature is only one part of application development. Making sure that feature is reliable, maintainable, appropriately secured and does not interfere with the rest of the application is equally important.

Looking back at the simple HTML, CSS and JavaScript portfolio I built during my undergraduate years, it is quite rewarding to see how that same project has evolved alongside my technical journey.

---

## Author

**Saee Desai**

Master of Science in Data Science

University of Maryland, College Park

[Portfolio](https://saeedesai.github.io/personal-portfolio-saee/) |
[GitHub](https://github.com/SaeeDesai) |
[LinkedIn](https://www.linkedin.com/in/saee-desai-237519206)

Built out of curiosity, with a lot of learning along the way.
