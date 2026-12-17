# Sync over Supabase REST (no Tailscale, no DB password on PCs) — design

Date: 2026-12-17. Status: draft for approval.
Repos touched: `picaloco_agent` (this repo), `filemaker_sync` (SQL, worker, token Edge Function,
the source of the vendored scripts), `picaloco_web` (removal of `api/agent-auth` at cutover only).

## Why

Any volunteer should be able to download the agent from the Picaloco website, enter the
registration key they were given, and sync. Today that only works on a PC that is on the
Tailscale network: the agent connects straight to Postgres on `huey` port 5432, which is not
reachable from the internet. Today the agent also fetches the real `picaloco_agent` database
password from `api/agent-auth` and holds it in memory. On 2026-12-16 a build also accidentally
baked that password into a public installer (v0.3.0-rc1, withdrawn, password rotated).

The user asked for "a professional common IT pattern": client devices hold no database
credentials, open no database connections, and talk only to an HTTPS API with a per-device key
that can be revoked.

## Goals

- A volunteer's PC needs only the agent, FileMaker plus its ODBC driver, internet access, and a
  registration key. No Tailscale, no VPN, no open ports.
- No database password on any PC, ever. Revoking a key cuts the PC off immediately: every
  `agent_api` function re-checks the key's license row on each call (added while planning).
- Supabase is the only public interface for sync: its REST API (`/rest/v1`) and one Edge Function
  (`/functions/v1/agent-token`), both already public through Tailscale Funnel → the `api-gw`
  gateway (Envoy). No new public service.
- Reuse the proven loading code (`db_dml_loader.py --mode migration_schema`, verification,
  manifest advance) unchanged, running on the server.
- The new API shows up in the `picaloco_rest` Swagger docs automatically.

## Non-goals

- Several PCs syncing different or overlapping FileMaker data. Ruled out by the user: one PC holds
  the master catalogue at a time (answer A, 2026-12-16). The job lock only stops two syncs
  running at once. It does not stop an out-of-date copy syncing later. Which PC is the master is
  an operational rule: when the master moves, revoke the old PC's key (Claude's call: no
  "master PC" flag in the system).
- Moving image uploads. The existing Vercel Storage relay (`api/agent-storage-*`) stays as is.
- Code signing and Norton reputation. A separate open thread.
- Rewriting the loader in SQL or REST calls (option 2, rejected as the biggest rewrite).

## Anti-goals (would be a failure even if it works)

- Any secret that grants database access shipped in, or fetched by, the installer.
- Exposing Postgres (5432) or any new port to the internet.
- A sync that reports success while rows silently failed to land. Today's verify-against-
  `rat.catalog` guarantee must survive.

## Approaches considered

1. **Ingestion API service on `huey`** (new Python web service behind `/agent/...`). Reuses the
   loader, but adds a second public service to secure and run. Dropped once the user pointed out
   that `picaloco_rest` already treats Supabase REST as the public API.
2. **Token exchange + Supabase REST, all logic as REST/SQL.** Standard, but means rewriting the
   2,000-line loader into SQL functions. Rejected as the biggest rewrite.
3. **Extend the Vercel relay.** Vercel cannot reach Postgres either, so this is option 2 plus a
   hop and Vercel's size and time limits. Dropped.
4. **2b, chosen by the user:** token exchange + Supabase REST for everything public, plus an
   internal-only worker on `huey` that runs the existing loader.

## Design

### Overview

```
Volunteer PC (agent)                                                  huey (Supabase, docker)
--------------------                                                  -----------------------
registration key ──POST /functions/v1/agent-token (anon key) ───────▶  Edge Function: check
                 ◀── {token (1h)} ───────────────────────────────────  rat.agent_licenses, sign JWT
read FileMaker (ODBC)                                                   role=picaloco_agent
  ── /rest/v1/rpc/agent_* (Bearer token) ──────────────────────────────▶  api-gw (Envoy) → PostgREST
                                                                          agent_api.* functions
                                                                          (landing table + job queue)
                                                                                │ NOTIFY
                                                                          sync-worker container
                                                                          (existing loader, local DB)
  ◀── poll rpc/agent_get_job ──────────────────────────────────────────── result, rejects, log
images ──POST /api/agent-storage-upload (unchanged) ──▶ Storage relay
```

### 1. Key → short-lived token (Supabase Edge Function on `huey`)

Changed 2026-12-17 from a Vercel endpoint to an Edge Function, at the user's choice, so the JWT
signing secret never leaves `huey`. The `supabase-edge-functions` container was fixed the same day.
It had crash-looped since setup because `volumes/functions/` was empty. It now runs
`supabase/edge-runtime:v1.74.0` with the standard `main` router and a `hello` test function.
Public `GET /functions/v1/hello` returns 200 when called with the anon key.

- New function `volumes/functions/agent-token/index.ts`.
  - Source lives in `filemaker_sync/supabase/functions/agent-token/` and is copied to `huey`.
    New folders are picked up per request; edits need `docker compose restart functions`.
  - Request: `POST /functions/v1/agent-token` with `{key}`.
  - The agent sends the public anon key as `apikey` and `Authorization: Bearer`, because the
    gateway requires it. The agent ships the anon key, which is public by design (it is already
    in the website's browser bundle).
- It checks the key against `rat.agent_licenses`, using the same hashing as
  `picaloco_web/lib/agentAuth.ts` `hashAgentKey`. It reads through `SUPABASE_DB_URL` or the
  service-role client, both available in the container.
- On success it returns `{token, expires_at}`.
  - `token` is an HS256 JWT signed with the container's `JWT_SECRET`. Claims:
    `role: "picaloco_agent"`, `sub: <agent_licenses.id>`, `iss: "picaloco-agent-token"`,
    `exp: now + 3600`.
  - The plan's first task proves PostgREST accepts a token minted this way (call one `agent_api`
    function with it) before anything is built on top.
- Invalid or revoked key → 403. Missing key → 400. Anything except POST → 405.
- **Security note:** the functions container runs with `VERIFY_JWT=false`, so the gateway lets
  anyone holding the public anon key call any function. Every function must therefore check
  authorisation itself. `agent-token` does this via the registration key. The `hello` test
  function is removed once `agent-token` works.
- Vercel needs no new secret. `api/agent-auth` (password handout) and the `AGENT_DB_PASSWORD`
  env are removed at cutover (see Rollout).

### 2. Database side (`filemaker_sync`, new SQL file `supabase/schema/agent_api.sql`)

- `GRANT picaloco_agent TO authenticator;` lets PostgREST switch into the role from the JWT.
- New schema **`agent_api`**, added to PostgREST's exposed schemas (`PGRST_DB_SCHEMAS` in
  `huey`'s Supabase `.env`, then restart the `rest` container). It contains **functions only**, no
  tables. This is the standard "API schema" pattern for PostgREST.
- The functions are `SECURITY DEFINER`, owned by a new NOLOGIN role `agent_api_owner` that has
  just the table rights they need. `picaloco_agent` gets `EXECUTE` on `agent_api` and nothing
  else. All of its direct table grants from `create_agent_role.sql` are revoked at cutover.
- New tables in `rat_migration` (not exposed):
  - `sync_jobs`:
    - `id uuid`, `license_id`, `kind` (`sync`), `status` (`staging|queued|running|done|failed`),
      `created_at`, `started_at`, `finished_at`, `heartbeat_at`.
    - `delta jsonb` (new/changed/repaired image_nos plus the scan's rowmodid/hash per image_no).
    - `result jsonb` (verified, rejected, counts, real-change counts), `log text`.
  - `staged_rows`: `job_id`, `table_name`, `seq`, `row jsonb`. This is a landing zone. The agent
    never needs column types.
- RPC functions (`/rest/v1/rpc/<name>`):
  - `agent_get_manifest(after text, lim int)`: pages of `(image_no, fm_rowmodid, row_hash)`.
  - `agent_get_catalog_image_nos(after text, lim int)`: pages of `rat.catalog.image_no`.
  - `agent_catalog_ids(image_nos text[])`: `image_no → id`, for image uploads.
  - `agent_begin_sync(delta jsonb)`: creates a job.
    - Refuses with a clear error if another job is `staging|queued|running` and its
      `heartbeat_at` is newer than 15 minutes. This enforces one master at a time.
    - A stale job is marked `failed` ("abandoned") and the new one starts.
  - `agent_stage_rows(job_id, table_name, first_seq, rows jsonb)`: appends one batch. Resending
    the same batch is harmless. Only allowed while the
    job is `staging`, only by the license that created it, and only for the 5 known staging
    tables.
  - `agent_request_load(job_id)`: sets `staging → queued` and runs `NOTIFY agent_sync_jobs`.
  - `agent_get_job(job_id)`: status, result, log tail. Own jobs only, checked against
    `auth.jwt()->>'sub'`.
  - `agent_cancel(job_id)`: only while the job is `staging` or `queued`.
- Request size: the agent sends at most 500 rows per `agent_stage_rows` call.

### 3. Worker (`filemaker_sync`, new `scripts/sync_worker.py` + container)

- A container added to `huey`'s `/home/huey/supabase/docker-compose.override.yml`. It is on the
  internal Docker network only, with no ports published. It connects to `db` as a dedicated
  NOLOGIN-from-outside role (`sync_worker`) with today's loader rights. Its password lives in
  `huey`'s `.env`.
- Loop:
  1. `LISTEN agent_sync_jobs`, with a poll every 30 s as a fallback.
  2. Claim a job with `UPDATE … SET status='running' WHERE status='queued' … FOR UPDATE SKIP
     LOCKED`.
  3. Rebuild the 5 `rat_migration` staging tables from `staged_rows` with
     `jsonb_populate_recordset`.
  4. Run the existing steps from `run_incremental_sync.py`: load (`db_dml_loader.py --mode
     migration_schema`), verify against `rat.catalog`, compare content hashes, `mark_loaded`
     for verified rows only, and write `rat.sync_status`.
  5. Write `result` and `log`, set `done` or `failed`, and update `heartbeat_at` throughout.
  6. Delete the job's `staged_rows` when done. Keep the job rows for 90 days.
- `run_incremental_sync.py` is split at its existing seams into `scan/diff` (agent),
  `extract` (agent) and `load/verify/advance` (worker). Load/verify/advance is moved, not
  rewritten.
- `reject_log` entries are written by the worker (it has DB access). Extract-stage rejects found
  on the PC travel inside the job's `delta`.

### 4. Agent (`picaloco_agent`)

- New `src/agent_api.py`: a small HTTPS client using the standard library (`urllib`), the same as
  `target_config.py` today.
  - Gets and caches the token. Refreshes it when under 5 minutes are left or on a 401.
  - Retries 3 times with backoff on network errors or 5xx.
- Vendored scripts get an "API mode", used whenever no direct DB is configured:
  - `db_sync_manifest`: `PgManifest` reads via `agent_get_manifest` (paged).
  - `run_incremental_sync` steps 1–2 run on the PC (scan, diff, repaired via
    `agent_get_catalog_image_nos`, extract). The PC builds the delta locally, then calls
    `agent_begin_sync` → `agent_stage_rows` (batches) → `agent_request_load`, then polls
    `agent_get_job` every 3 s and streams its log into the agent's Sync log.
  - `filemaker_extract`: writes staging rows through `agent_stage_rows` instead of generated
    `INSERT` SQL. In API mode the `--ddl` path (drop/create staging tables) is skipped. The
    server owns the staging table shapes.
  - `upload_images_oci`: `image_no → id` via `agent_catalog_ids`. Uploads stay on the relay.
  - The quarantine `.xlsx` is still written on the PC, from its own extracted rows plus the job's
    `rejected` list.
- Removed: `_secret.py` support, `ensure_password`, `RAT_TARGET_PWD_OCI` plumbing, and psycopg2
  from the frozen app (Test Supabase becomes "get a token + call `agent_get_job(null)`-style
  ping").
- The bridge, UI and events are unchanged. Connections → Supabase shows
  "Connected (API, key …abcd)".
- Check Sync (dry run) needs only the scan, `agent_get_manifest` and
  `agent_get_catalog_image_nos`. No job is created.

### 5. Errors the user can see

- Key revoked or invalid: "This registration key was rejected. Ask the Picaloco team for a new
  one."
- Another sync is running: "Another PC is syncing (started HH:MM). Try again later."
- A job fails on the server: the Sync log shows the worker's log tail and "Sync failed on the
  server; nothing was marked as synced." The manifest is not advanced, so the next run retries.
- Network lost during staging: retries, then fails the job via `agent_cancel`. The server marks
  staging jobs abandoned after 15 min anyway.

## Rollout

1. Server first, side by side with today's path:
   - Apply `agent_api.sql`, expose the schema, deploy the worker.
   - Deploy the `agent-token` Edge Function.
   - The old direct-DB path keeps working for this PC (Tailscale).
2. Agent 0.4.0-rc with API mode. Test on this PC with Tailscale **disconnected**: Check Sync,
   Sync with a small real delta, a failed load (a bad row ends up in rejected), a revoked key,
   two syncs at once.
3. Cutover:
   - Revoke `picaloco_agent`'s table grants and set `NOLOGIN`.
   - Remove `api/agent-auth` and the `AGENT_DB_PASSWORD` Vercel env.
   - Agents 0.2.0/0.3.0 stop syncing at this point. That is acceptable because only one PC syncs
     and it gets upgraded first.
4. Release 0.4.0 and point the website download at it.

The 0.3.0 UI (PR #1) merges once its Windows checklist passes. The website keeps linking 0.2.0
until 0.4.0, because the website should not offer a version that needs Tailscale.

## Testing

- `filemaker_sync`: pytest for the worker against a disposable Postgres (docker), covering claim,
  materialise, load, verify, and the failed and abandoned paths. SQL tests for the `agent_api`
  functions: wrong license, wrong state, unknown table, a second concurrent job.
- `filemaker_sync`: Deno tests for `agent-token` (valid, revoked, missing key, wrong method,
  claims and expiry), with the license lookup faked.
- `picaloco_agent`: pytest for `agent_api.py` (token refresh, retries, 401 → refresh once) with a
  fake HTTP server, and API mode of the vendored scripts against recorded responses.
- End to end: rollout step 2.

## Left to the builder

- Exact SQL for grants and function bodies, the worker's process layout, the polling interval,
  and the batch size within the stated bounds.
- How the vendored-script split is expressed (flags vs new modules), provided `filemaker_sync`
  remains the single source of truth and `picaloco_agent/vendor/scripts` is re-vendored from it.

## Calls made by Claude (not discussed with the user)

- **API schema with functions only.** `agent_api` exposes functions and no tables; the role gets
  `EXECUTE` and nothing else.
- **Landing table.** A `staged_rows` table holding jsonb, rather than exposing the staging
  tables.
- **Token.** Issued by our own Edge Function, not Supabase Auth's user logins, and lasts 1 hour.
  The agent ships the public anon key.
- **Worker.** Runs as a container in the existing compose stack (not systemd) and wakes on
  `LISTEN/NOTIFY` with a 30 s poll as a fallback.
- **Job timeout.** A job counts as stale after 15 minutes without a heartbeat, which enforces
  one master at a time.
- **Release plan.** UI PR merges first; the website stays on 0.2.0 until 0.4.0.
- **Deployment on huey.** All of it (SQL, `.env`, compose) is run by the user, because live DDL
  is blocked for Claude (see `create_agent_role.sql`).
