# Changelog

## 0.10.1 (2026-12-02)

- `refresh_org_cache` takes optional `progress(phase, **fields)` and `should_stop()` hooks, so a
  host app can show progress and stop a sync. A stopped run saves what it fetched, never prunes,
  and the next run picks up the rest.
- Tidy: CI and the README lint the whole repo (tests and examples too), and the unused imports
  that turned up are gone.

## 0.10.0 (2026-12-02)

### Breaking

- `SpeedhiveClient` raises `SpeedhiveHTTPError` for an error status and
  `SpeedhiveResponseError` for a success status whose body is not JSON. Before, an error status
  crashed with `AttributeError`, and a bad body quietly became `None` or `[]`.
- `anthropic` is now the optional `[llm]` extra: `pip install "speedhive-tools[llm]"` for Claude
  parsing.
- `speedhive.UnexpectedStatus`, `speedhive.UNSET` and `speedhive.Response` are now the generated
  client's own objects; the old copies never matched what the client raises or checks.

### Fixed

- 429, 502, 503 and 504 responses are retried (honouring `Retry-After`) instead of raising
  `RuntimeError` on the first retry. Retried responses are closed. Requests default to a
  30-second timeout instead of none.
- `sync-org`: an interrupted or partly failed refresh no longer makes unfetched events look
  cached. Failed events (API or network errors) are reported and retried next run, and given up
  on after 3 failed runs in a row. A capped run (`--max-events`) no longer makes the next run
  download everything again. A full refresh prunes only after an uncapped run with no failures,
  and a failed request never overwrites cached data.
- The `export-events`, `export-sessions`, `export-results`, `export-laps`, `export-lap-chart`,
  `export-announcements` and `export-championships` commands run. They were listed in `--help`
  but never dispatched, and built their client with an invalid call.
- Track records:
  - One strict lap-time parser everywhere. `1:02:03.5` is 1 h 2 min 3.5 s, not 62 s, and
    `nan`, `inf` and negative parts are rejected.
  - A record whose time will not parse goes to Rejected (`unparseable_lap_time`) instead of
    disappearing.
  - The parse cache is versioned, so parser fixes reach announcements scanned before.
  - Manual adds and edits refuse an invalid lap time.
  - Approve-all can no longer approve the same record twice after a crash.
  - A per-organization lock (`org_lock`) stops a scan and an edit made at the same time from
    overwriting each other. A scan holds it only while comparing and saving, not while parsing.
    The lock uses `fcntl` where available (Linux, macOS) and a thread lock elsewhere.
- Claude parsing:
  - Announcements are sent in batches of 200, each text once, as JSON lines; one announcement
    can no longer fake another's line.
  - A lap time or class that is not in the announcement makes the record uncertain (reviewed,
    never auto-accepted).
  - A failed batch is retried next scan instead of failing the whole scan.
  - One SDK client is reused, and an empty reply raises a clear error.
- The track-records folder defaults to `<SPEEDHIVE_DATA_DIR>/orgs`, next to `settings.json`,
  instead of a fixed `./data/orgs`.
- `RateLimiter` can be reused across event loops.
- The parse cache is rebuilt once after upgrading (its format is versioned now), so the first scan
  of an organization that uses Claude parses every announcement again.
- The Gotify notification sends its token in a header, not the URL.
- `__version__` reports the installed version.

### Changed

- The README is rewritten: install from PyPI, the full command list, errors and retries, the
  track-record workflow, alias-map format, file layout and release steps.
- Releases stop on a failing test or lint, or a tag that doesn't match the version.
- Removed `requirements.txt` and `RELEASE_TRIGGER.txt`. `settings.json.example` lists only
  settings the library reads.

## 0.9.20 and earlier

See the [GitHub releases](https://github.com/cosmoslab58/speedhive-tools/releases).
