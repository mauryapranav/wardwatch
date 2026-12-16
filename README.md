# WardWatch | Local civic reporting demo

A resident spots a pothole. Before they submit a photo, WardWatch checks for nearby reports so they can support an existing complaint or create a separate one.

**Try it with two residents.** Submit a report, switch residents and pick a nearby road. Open the suggested report and add support. Move farther away to see how the distance check changes the results. Follow the report through resolution and review the evidence.

FastAPI and PostgreSQL with PostGIS handle location queries, membership and report history. The map is illustrative. Resident accounts and municipal actions are simulated. Reports and photos persist locally across restarts.

This is a local demonstration. The legacy hackathon deployment is incomplete and should remain disabled.

## Run the recruiter demo on Windows

From this repository with Docker Desktop, uv and Node installed, run the following in PowerShell. On a fresh checkout only, first run `python scripts/init_local_env.py` to create the ignored local database configuration. Never overwrite an existing .env.

```powershell
uv run --locked python -m scripts.start_demo
```

Open http://127.0.0.1:8091/ after startup. Ctrl+C stops the server. The Docker volume and .local-data/browser-demo keep reports and images between runs. The launcher uses the default local development database on port 55432 and refuses hosted identity settings. The regular server has no demo users or progress simulator.

1. Resident 1 opens at the sample point. The map is an offline illustration. Click a road to change coordinates or a coloured pin to open a report. The exact coordinates are shared within this synthetic demo.
2. An active report of the same category within 150 metres triggers a warning. PostGIS computes distance on Earth and checks the radius before rounding metres for display. A match is a suggestion. Separate issues can be close together.
3. Support the nearest issue or choose **Report separately**. Select a synthetic sample or a still JPEG, PNG or WebP under 6 MiB, then submit. Use synthetic content only. Anyone with access to this local app can switch users.
4. Simulate acknowledgement and work, then attach an after image. Switch to the other resident, open the pin and support the issue if needed. Compare the images and confirm resolution. The repair submitter cannot confirm their own repair.
5. Reload. Resolved reports remain on the map and drop out of suggestions. Mean first response measures creation to first acknowledgement, excluding pre-seeded transitions. A dash means no measured responses. These times measure the demo, not city performance.

The four starting reports are synthetic and inserted once. Changes persist, so subsequent presentations may show different matches. The display is intended for this small local dataset. No public hosting, live street tiles, Google ADK inference or messages to authorities are involved.

## Current progress

- Upgrade journal with actual IST timestamps, evidence and confidence.
- One-time review cycles after three upgrades; reviewed entries are excluded from later cycles.
- Legacy deploy command disabled; fake HTML pages and old Functions are no longer hosting targets.
- Legacy seed scripts require an explicit loopback emulator and a `demo-` project.
- HTTP-client INFO/DEBUG URL logging is suppressed to address the audited Maps-key/GPS leak.
- A FastAPI foundation serves a React/TypeScript preview and reports actual database readiness.
- Local PostgreSQL/PostGIS migrations and constraint tests run against a separate synthetic-data database.
- Repeatable checks and GitHub Actions definitions exist; hosted Actions execution is unverified.
- Verified token identity, database workspace access, sanitized private development photos and persisted reporting/support/nearby APIs.

The active API now verifies Supabase-style signed identity tokens, loads workspace roles,
sanitizes private development photos and saves reports, supporters and immutable audit events.
Nearby reports use PostGIS filtering and pagination. The web app includes configured Google
sign-in, report submission, retry, nearby search and support controls.

Local HTTP/database tests verify those APIs. Hosted sign-in, hosted private storage and
the complete browser-to-cloud workflow remain unverified. ADK analysis, maps and reviewer
decisions remain unfinished. The default preview keeps reporting disabled until its
connections are configured. Old Firebase routes are not mounted in the active API.

**Deployment is blocked:** the locked ADK dependency currently requires an affected
OpenTelemetry release. See [SECURITY.md](SECURITY.md). The security check deliberately fails.

## Intended stack

Python 3.12, FastAPI, Google ADK, Gemini, React/TypeScript/Vite,
Supabase PostgreSQL/PostGIS/Auth/private Storage, Cloud Run and Cloud Tasks.
Exact tested versions will be recorded in dependency lockfiles and the upgrade log.
The implementation plan is `D:/programming/WARDWATCH/PLAN.md` in this workspace.

`portal/`, `mobile/`, `functions/` and `agents/` are recoverable legacy work.
Their existence is not a working-feature claim. Do not run their deployment commands.
The legacy Firebase rules have unresolved audit findings; this change does not
change already-deployed cloud rules or remove any live resource.

## Run the development foundation

Run from this repository folder. Tested locally with Python **3.12.10**, uv **0.12.7**,
Node **24.13.0**, Docker **29.5.2** and Compose **5.1.3**. Dependencies are locked in
`uv.lock` and `web/package-lock.json`; use them instead of the legacy `api/venv`.
PostGIS adds geographic distance queries to PostgreSQL.

```powershell
uv sync --locked
python scripts/init_local_env.py
docker compose up -d --wait
uv run --locked alembic upgrade head
cd web
npm ci --ignore-scripts
npm run build
cd ..
uv run --locked uvicorn api.main:create_app --factory --host 127.0.0.1 --port 8080 --no-access-log
```

Open `http://127.0.0.1:8080`. The setup script creates random local credentials in
ignored `.env` and refuses to overwrite an existing file. The database listens only
on this computer, on port **55432**, and stores development data in a Docker volume.
Stop it with `docker compose stop`; retain the volume while you need its data.
The generated account is a local migration/test administrator, not a production runtime role.

`/health` checks the API process. `/ready` also checks database connectivity and
the expected migration. `/api/v1/status` states which features are implemented.
A migration is a versioned database structure change. This initial migration has
no automatic destructive rollback; apply subsequent forward migrations instead.
The API schema is available as `/openapi.json` in development only; the interactive
documentation page is disabled because it requires external/inline scripts that
the application's content security policy blocks.

## Connect identity for local development

In your own Supabase project, enable Google sign-in and use asymmetric signing keys
(ES256 or RS256). JWT means a signed token identifying the signed-in account. The API
checks its signature, issuer, audience and expiry. Legacy HS256/shared-secret tokens,
anonymous accounts and service-role tokens are intentionally rejected.

Add your project's HTTPS URL and **publishable** key to the ignored `.env`, using the
names in `.env.example`. A publishable key is browser-visible; never substitute a
service-role or secret key. Add `WARDWATCH_LOCAL_PHOTO_DIR=.local-data/photos` for local
uploads. This directory is private, ignored by Git and forbidden in production mode.
Allow `http://127.0.0.1:8080/` as a development sign-in redirect in Supabase, then restart
the API. Set up Google's provider credentials in Supabase's dashboard, never in this repository.
Follow [Supabase Google sign-in](https://supabase.com/docs/guides/auth/social-login/auth-google)
and [signing-key documentation](https://supabase.com/docs/guides/auth/signing-keys).

Sign in once, copy that account's UUID from Supabase Auth's user list, and explicitly
grant it access to the **local synthetic workspace**:

```powershell
uv run --locked python -m scripts.create_demo_workspace --user "YOUR_AUTH_USER_UUID" --role citizen
```

The command refuses production mode, remote databases and database names other than
`wardwatch_test`. It can also grant `reviewer` or `admin` when explicitly requested;
there is no browser role-grant endpoint. Reload the page after provisioning.
Accounts are not automatically added to any workspace. A Firebase UID is not a Supabase UUID.

Google sign-in and refresh use the official browser SDK with PKCE, a verification step
that binds the redirect to the browser that started sign-in. The SDK persists the browser
session; the API accepts tokens in authorization headers and ignores browser-supplied
workspace roles. Local sign-out removes this browser session; an already-issued access
token may remain valid until expiry. No immediate provider-side revocation is claimed.

Photo reads require workspace access plus ownership, a reviewer role or campaign membership.
Uploads lose EXIF metadata and are re-encoded, but visible faces/addresses are not redacted.
The current local adapter needs orphan-file reconciliation/retention and a verified private
Supabase Storage adapter before production. Production photo uploads remain disabled.

Report retries use a persisted request key so a lost response cannot create a second
campaign. An interrupted photo upload can leave an unattached photo; each user is limited
to 20 unattached uploads. Submission fields are kept in memory during retry and are lost
on a full page reload. Manual coordinates are temporary until the map picker is built.

## Verify a change

After dependency installation and migration:

```powershell
uv run --locked python scripts/check.py --database
uv run --locked python scripts/check.py --database --security
```

The first command runs scoped Python lint, unit tests, interface tests/build and real
PostGIS integration tests. Integration tests refuse writes unless the host is local
and the database is named `wardwatch_test`; they roll back their synthetic fixtures.
The second adds vulnerability checks and currently fails on the documented advisory.
Lint means automated checks for suspicious or invalid code; integration tests check
components working together rather than replacing the database with a fake.

The private schema revokes default browser access. Cross-user/workspace API denials are
tested locally with real signatures and PostGIS; hosted Supabase Auth/Storage and production
role grants remain **unverified**. Private-schema grants do not replace server authorization.
CI means checks run automatically on GitHub; its workflow definition is present,
but it has not been pushed or executed there in this upgrade.

## Local safety/journal checks

```powershell
python -B -m unittest discover -s tests -v
python -B scripts/upgrade_log.py pending
```

Some Windows sandboxes deny temporary-file/network-loop operations. Run these
tests from a normal local terminal when that occurs; record the actual limitation.

## Upgrade log

Read [UPGRADE_LOG.md](UPGRADE_LOG.md). `UPGRADE_LOG.json` is the source of truth;
the script generates the readable Markdown view. Confidence is scoped to actual
checks, not a numerical probability or a claim about untested integrations.

```powershell
python scripts/upgrade_log.py record --title "Change description" --change "Actual change" --verification "Command and observed result" --confidence medium --limitation "What remains unverified"
python scripts/upgrade_log.py pending
python scripts/upgrade_log.py recheck U001 U002 U003 --verification "Recheck evidence" --confidence high --limitation "Remaining integration gap"
```

Only recheck after running additional checks and addressing findings. A second
recheck of the same entry is rejected. If that code changes later, record a new
upgrade; do not reopen old review cycles. `render` regenerates the Markdown view.
