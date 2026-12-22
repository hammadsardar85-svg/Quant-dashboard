# Papu Staleness Audit

Read-only source review: 2026-12-22.
No Papu cycle ran and no Papu or Turso data was written.

## Repository and Tests
- Last papu/ commit hash:
  4dab409950e81860a5d70bf9b8573036e2f85a3a.
- Date: 2026-12-15.
- Subject: Fix horizon grading, top-down sync, chart overlays,
  and calibration bounds.
- tests/test_papu.py: 22 passed.

## Environment and Storage
- quant_reader.py directly reads no environment variables.
- It accepts a read-only Store or opens Store(readonly=True).
- It reports the selected backend; source supports Turso or SQLite.
- papu_runner.py reads PAPU_TURSO_DATABASE_URL and
  PAPU_TURSO_AUTH_TOKEN, then shared TURSO_DATABASE_URL and
  TURSO_AUTH_TOKEN as fallback.
- It also reads PAPU_GEMINI_API_KEY, GEMINI_API_KEY,
  PAPU_DISCORD_WEBHOOK_URL, and DISCORD_WEBHOOK_URL.
- PAPU_LOG_LEVEL is read by papu_runner.py.
- PAPU_MEMORY_PATH is read by PapuMemory for its local path.
- Local environment booleans:
  PAPU_TURSO_DATABASE_URL=False; PAPU_TURSO_AUTH_TOKEN=False.
  TURSO_DATABASE_URL=False; TURSO_AUTH_TOKEN=False.
  PAPU_GEMINI_API_KEY=False; GEMINI_API_KEY=False.
  PAPU_DISCORD_WEBHOOK_URL=False; DISCORD_WEBHOOK_URL=False.
  PAPU_LOG_LEVEL=False; PAPU_MEMORY_PATH=False.
- Local Papu Turso pair resolution=False.
- Workflow env mappings exist for both Turso pairs, Gemini keys,
  and Discord webhook names; configured values were not checked.
- Without resolved Turso settings, PapuMemory falls back to SQLite.
- The QF reader uses a read-only Store; backend may be SQLite or
  unavailable when no local QF database exists.

## Top Three Staleness Risks
1. Papu source has no newer commit than 2026-12-15.
2. The current process resolves no Turso pair, so local execution
   falls back to isolated SQLite rather than shared Papu memory.
3. The runner is scheduled every two hours, not continuously, and
   blocks dispatch if any of five active QF windows is missing or
   stale.

The workflow's referenced secret configuration and recent cloud
run results were not verified in this local read-only review.
