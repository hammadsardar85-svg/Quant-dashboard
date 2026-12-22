# Architecture and Operations Notes

## Three Subsystems

- Quant Dashboard is the parent Streamlit app, assembled in `app.py`.
- Quant Forecast displays persisted plans for `1h`, `4h`, `1d`, `1w`,
  and `1M`. A Google VM worker is its sole writer.
- Papu is a separate market-behavior analyst with memory, study, and
  notification workflows.

## File and Module Map

- `app.py`: dashboard routing, settings, and screen assembly.
- `core/store.py`: shared Store, QF credential routing, DB fingerprint.
- `core/agents/`: provider settings, scheduled analysis, and judgments.
- `core/alerts.py`: Discord and Telegram alert dispatch.
- `core/qf_horizons.py`: locked forecast math and A/B plan contract.
- `core/qf_selfaudit.py`: locked QF persistence and grading.
- `core/qf_policy.py`: locked QF policy and calibration settings.
- `core/framework_lock.json`: hashes for protected QF files.
- `ui/`: Streamlit panels and charts.
- `papu/`: Papu memory, analysis, quant reader, and voice.
- `worker.py`: continuous Google VM Dashboard/QF worker.
- `scripts/papu_runner.py`: scheduled Papu job.
- `scripts/check_secret_routing.py`: value-free settings diagnostic.
- `.github/workflows/`: tests, main sync, and Papu schedule.

Locked QF files:
`core/qf_horizons.py`, `core/qf_selfaudit.py`, `core/qf_policy.py`,
and `core/framework_lock.json`. Verified math hash prefix: `8af39ec8`.
`AUTO_CALIBRATION_ENABLED=False`; keep calibration disabled unless
explicitly approved. Preserve the A/B contract for plan validation,
display, and grading.

## Database Identity Map

- `quant-ezzyeak`: live QF DB, host_sha10 `014ef014fc`.
  The Google VM worker is the sole QF writer; hosted UI access is RO.
- `quantf-maddyk`: retired QF DB and legacy shared QD DB,
  sha10 `fe585cafc1`.
- `papu-brain-maddyk`: dedicated Papu memory DB.

Never infer QF identity from shared `TURSO_*`. Compare only the
non-secret host fingerprint; do not log or paste database URLs.

## Secret Routing Matrix

- `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`: QD shared Store.
  Streamlit Cloud Secrets for hosted QD; Google VM environment for the
  worker; local `.env` for development. Papu GitHub Actions uses these
  only as its shared-store fallback.
- `QF_TURSO_DATABASE_URL`, `QF_TURSO_AUTH_TOKEN`: QF-specific hosted
  Streamlit Secrets. Local env or workspace `.env` is supported.
- `~/.qf_env`: private mode-600 Codespace fallback for QF. It is not
  available on Streamlit Cloud.
- `PAPU_TURSO_DATABASE_URL`, `PAPU_TURSO_AUTH_TOKEN`: Papu GitHub
  Actions Secrets, Papu UI Streamlit Secrets, or local runner env.
  Papu prefers these over shared `TURSO_*`.
- `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `TYPESAFE_API_KEY`:
  Streamlit Secrets and Google VM environment for app/worker features.
- `PAPU_GEMINI_API_KEY`: Papu GitHub Actions Secrets or local runner
  env; Papu falls back to `GEMINI_API_KEY`.
- `DISCORD_WEBHOOK_URL`, `PAPU_DISCORD_WEBHOOK_URL`: Streamlit Secrets,
  Google VM environment, and Papu GitHub Actions Secrets.
  Papu voice prefers its dedicated key; general alerts prefer shared.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`: Streamlit Secrets and
  Google VM environment. The Papu workflow does not map these keys.
- `UPSTREAM_SYNC_TOKEN`: GitHub Actions Secrets for main synchronization.
- `OPENROUTER_API_KEY` and `TYPESAFE_API_KEY` are unused by Papu's
  scheduled workflow. Papu maps Gemini only.
- `LLM_PROVIDER`, `SPECIALIST_MODEL`, `DIRECTOR_MODEL`,
  `LLM_MAX_CONCURRENCY`: non-secret environment or Streamlit settings.
- `PAPU_MEMORY_PATH`, `PAPU_LOG_LEVEL`, `TI_DATA_DIR`: runtime settings,
  not credentials.

Rotate credentials exposed in chat. Do not rotate `UPSTREAM_SYNC_TOKEN`
for this incident; it was not pasted. Never put credential values in
this file, `MEMORY.md`, examples, logs, or chat.

## QF Credential Precedence

The QF screen resolves settings in this strict order:

1. `QF_TURSO_*` from process env, workspace `.env`, or Streamlit Secrets.
2. Private `~/.qf_env` for local Codespace auditing.
3. Shared `TURSO_*` only if both sources above are absent.

The shared fallback is risky: QD's shared DB may be retired for QF.
The screen shows source, backend, and host_sha10; a shared fallback or
retired DB hash raises a red warning. Hosted QF must use `QF_TURSO_*`
for `quant-ezzyeak` with a read-only token.

## Worker and Deploy Flow

The Google VM worker is the only QF writer. It runs continuously and
auto-deploys from `main` on a two-minute cadence. Do not add a second
worker timer. GitHub Actions forwards `origin/main` to `upstream/main`
when the sync secret is configured. Papu runs on its separate scheduled
GitHub Actions workflow.

## Missing-Plan Runbook

1. Read the QF route caption and confirm source, backend, and hash.
2. If the screen warns about shared fallback or retired identity, set
   hosted `QF_TURSO_*` in Streamlit Secrets to the live QF DB, read-only.
3. Restart/redeploy the hosted app and verify its route caption again.
4. Run `python scripts/check_secret_routing.py` for local key booleans,
   selected source, and host hash only.
5. If identity is correct, check worker health and current-window rows
   using read-only SELECT queries.
6. Treat Store/open/read errors as unknown, not as worker lateness.
   Never run `worker.py --once` or write to Turso when auditing.

At the start of future chats, paste this `APPNOTES.md` and the latest
section of `MEMORY.md`.

## Finalized Operational State (2026-12-22 05:04 PKT)
- PR #53 merged at dca9b77; hosted QF UI verified live on
  quant-ezzyeak (source=QF_TURSO_*, host_sha10=014ef014fc).
- Auto-recalibration remains LOCKED (no self-prompting).
- All math changes require human + analyst audit sign-off.
- Daily audit: bash ~/qf_boot.sh + /tmp/qf_full_audit.py (RO).
- Never save secrets in git, MEMORY.md, APPNOTES.md, or Turso.
- Next chat: paste APPNOTES.md + MEMORY.md tail + audit log.
