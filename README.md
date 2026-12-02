# speedhive-tools

A Python client, SQLite cache, analyzers and command-line tool for
[MYLAPS Speedhive](https://speedhive.mylaps.com) race results. It powers the
[speedhive-tools-ui](https://github.com/cosmoslab58/speedhive-tools-ui) dashboard,
and works on its own with no web UI.

## Install

```bash
pip install speedhive-tools
```

The package is called `speedhive-tools` on PyPI; in Python you `import speedhive`.
Installing it also gives you the `speedhive` command. Python 3.10 or newer.

Claude-assisted parsing of race-control announcements is optional and needs one extra:

```bash
pip install "speedhive-tools[llm]"
```

## Quick start

```bash
# Pull one organization's events, sessions, results and laps into a local SQLite cache
speedhive sync-org --org 30476

# Lap-time consistency report from that cache
speedhive report-consistency --org 30476 --min-laps 20 --top 10
```

```python
from speedhive.wrapper import SpeedhiveClient

client = SpeedhiveClient.create()
for event in client.iter_events(30476):
    print(event["name"])
```

Speedhive's public results API needs no account. `--token` (or `SpeedhiveClient.create(token=...)`)
is only for endpoints that require one. Be considerate with bulk pulls: use incremental
syncs and the rate limiter below, and follow MYLAPS' terms of use.

## Command line

Run `speedhive <command> --help` for every flag. Cache commands read and write the SQLite
database at `SPEEDHIVE_DB_PATH` (default `./data/speedhive.db`).

**Cache**

| Command | What it does |
| :-- | :-- |
| `sync-org --org ID [--mode full\|incremental] [--max-events N]` | Fetch an organization into the cache. Incremental (default) fetches only events not fetched before. A failed event (API error or network error) is reported and retried on the next run (exit code 1); after 3 failed runs in a row it is given up on. Full mode prunes events gone upstream, but only after an uncapped run with no failures. |
| `import-dump --org ID --dump-dir DIR` | Load an offline NDJSON dump into the cache |
| `export-db-dump --org ID --output-dir DIR` | Write the cached organization out as NDJSON files |
| `export-dump --org ID --output DIR` | Scrape straight from the API to NDJSON, no database |

**Analysis** (from the cache)

| Command | What it does |
| :-- | :-- |
| `report-consistency --org ID [--min-laps N] [--top N] [--ignore-outliers]` | Per-driver lap consistency, plus most improved and most declined |
| `extract-driver-laps --org ID --driver NAME` | Every lap for one driver (fuzzy name match) |
| `export-lap-records --org ID -o FILE` | Fastest laps as NDJSON |

**Track records** (see below)

| Command | What it does |
| :-- | :-- |
| `refresh-track-records --org ID` | Sync the cache if it is stale, then scan |
| `scan-track-records --org ID` | Scan the existing cache only |
| `export-track-records --org ID --output FILE` | Records found in announcements, as NDJSON |
| `export-curated-track-records` / `import-curated-track-records` | Move the approved list in and out (`--mode merge\|replace`) |

**Raw API exports** (no cache; JSON or CSV to stdout or `-o FILE`)

| Command | Argument |
| :-- | :-- |
| `export-events ORG_ID [--limit N]` | organization ID |
| `export-sessions EVENT_ID` | event ID |
| `export-results SESSION_ID` / `export-laps SESSION_ID` / `export-lap-chart SESSION_ID` | session ID |
| `export-announcements --session ID` or `--org ID` | either |
| `export-championships --org ID` or `--championship ID` | either |

**Setup**: `speedhive configure --org ID` walks through an organization's settings
(parser engine, Anthropic key and model, minimum laps).

Some commands also answer to their module names: `analyze-consistency` →
`report-consistency`, `analyze-driver-laps` → `extract-driver-laps`, `refresh-org-cache` →
`sync-org`, `import-sqlite-dump` → `import-dump`, `export-full-dump` → `export-dump`.

## Python API

| Module | What's in it |
| :-- | :-- |
| `speedhive.wrapper.SpeedhiveClient` | Organizations, events, sessions, results, laps, lap charts, announcements, championships |
| `speedhive.storage.SpeedhiveStorage` | The SQLite cache: save and load per entity, prune per organization |
| `speedhive.workflows` | `refresh_org_cache`, `import_sqlite_dump`, and the track-record workflow in `track_records/` |
| `speedhive.analyzers` | `analyze_consistency`, `analyze_results` (wins, podiums, driver directory), `analyze_class_pace`, `analyze_driver_laps` |
| `speedhive.exporters` | NDJSON exporters for every entity, lap records, curated records and full dumps |
| `speedhive.settings` | Per-organization settings, shared by the CLI and host apps |

```python
from speedhive.analyzers.analyze_consistency import load_session_types_from_storage
from speedhive.analyzers.analyze_results import get_wins_podiums_rankings
from speedhive.storage import SpeedhiveStorage

storage = SpeedhiveStorage("data/speedhive.db")
results = storage.load_results_payloads(30476)
session_map = load_session_types_from_storage(storage, 30476)
most_wins, most_podiums = get_wins_podiums_rankings(results, session_map)
```

### Errors and retries

Rate limits (429) and gateway errors (502, 503, 504) are retried up to 3 times. The client
waits as long as the server's `Retry-After` header asks (capped at 5 minutes), otherwise
1, 2, then 4 seconds. Requests time out after 30 seconds.

When a request still fails, `SpeedhiveClient` raises instead of returning an empty result,
so a failed request never looks like "no data":

- `speedhive.SpeedhiveHTTPError`: the API answered with an error status (`.status_code`, `.content`)
- `speedhive.SpeedhiveResponseError`: a success status with a body that is not JSON

Both subclass `speedhive.SpeedhiveError`.

### Rate limiting

For bulk work you can also pace requests up front and cap how many run at once. It is
opt-in; one limiter is safe to share across threads and event loops.

```python
from speedhive.client import Client
from speedhive.ratelimit import RateLimiter
from speedhive.wrapper import SpeedhiveClient

limiter = RateLimiter(requests_per_second=6.0, max_concurrency=4)
client = SpeedhiveClient(client=Client(base_url="https://api2.mylaps.com", rate_limiter=limiter))
print(limiter.stats())
```

## Track records

Race control announces new records in session announcements ("New Track Record (1:01.861)
for FA by ..."). The track-record workflow finds those, compares them with an approved list,
and queues anything new for a person to review.

1. **Scan** (`scan-track-records`) parses every announcement in the cache. Results are
   cached per announcement, so later scans only parse new ones.
2. Each find becomes a **candidate** in `candidates_pending.ndjson`, unless it is already
   approved, already rejected, or a near-duplicate.
3. Finds that should not be trusted go straight to `rejected.ndjson` with a reason:
   `not_a_race_session` (only race laps count), `unparseable_lap_time`, `ambiguous` (an
   unknown class; see the alias map), or `llm_uncertain` (Claude was unsure, or the lap time
   or class it returned is not actually in the announcement). Rejected entries can be restored;
   an `unparseable_lap_time` one comes back rejected, so add it by hand with the correct time.
4. **Review**: approve candidates into `curated.ndjson` in speedhive-tools-ui, or all at once
   with `speedhive.workflows.track_records.curation.approve_all_candidates(paths)`.

Parsing is regex by default. To use Claude instead, install the `[llm]` extra, set
`"parsing": {"engine": "llm"}` in the organization's `settings.json`, and provide
`ANTHROPIC_API_KEY`. Announcements go to Claude in batches of 200, each text sent once; a
batch that fails is retried on the next scan.

Every library function that changes these files takes a per-organization lock
(`speedhive.stores.track_records.org_lock`), so a scan and an edit made at the same moment do
not overwrite each other. A scan holds it only while comparing and saving, not while parsing.
A host app that writes these files itself should take the same lock.

**Class aliases** (`track_records/class_alias_map.json`) map the class names announcers use
onto your canonical ones, and list names that always need a person to decide:

```json
{
  "aliases": {"FORMULA ATLANTIC": "FA", "SPEC MIATA": "SM"},
  "always_review": ["GT"]
}
```

## Configuration

| Variable | Meaning | Default |
| :-- | :-- | :-- |
| `SPEEDHIVE_DATA_DIR` | Root for settings and track-record files | `./data` |
| `SPEEDHIVE_DB_PATH` | SQLite cache | `<data dir>/speedhive.db` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Claude parsing (per organization: append `_<org_id>`) | no key; `claude-haiku-5-5` |
| `TRACK_RECORDS_STALE_HOURS` | Cache age before `refresh-track-records` syncs again | `20` |
| `GOTIFY_URL`, `GOTIFY_APP_TOKEN` | Optional push to a Gotify server when new candidates appear | off |

A `.env` file in the working directory is read by the CLI. Per-organization settings live in
`settings.json` (see [`settings.json.example`](settings.json.example)); a value there wins over
the environment.

```
<SPEEDHIVE_DATA_DIR>/
├── speedhive.db
└── orgs/<org_id>/
    ├── settings.json
    └── track_records/
        ├── curated.ndjson              approved records, each with its edit history
        ├── candidates_pending.ndjson   waiting for review
        ├── rejected.ndjson             rejected, with reasons (restorable)
        ├── class_alias_map.json        class aliases (above)
        ├── announcement_parse_cache.json
        └── history/                    one candidates file per scan
```

The NDJSON files have one JSON object per line. The first line may be a `{"_meta": ...}`
header with file-level fields.

## Development

```bash
git clone https://github.com/cosmoslab58/speedhive-tools
cd speedhive-tools
pip install -e ".[dev]"
pytest
ruff check src/
./speedhive --help        # run the CLI from the checkout without installing
```

`src/speedhive/generated/` is generated with
[openapi-python-client](https://github.com/openapi-generators/openapi-python-client) from
Speedhive's OpenAPI document. Don't edit it by hand: regenerate it, and write the spec URL and
generator version in the commit message (the original run did not record them).

**Releasing**: update `version` in `pyproject.toml` and `CHANGELOG.md`, commit, then push a tag
`vX.Y.Z` that matches. GitHub Actions runs lint and the tests, builds, publishes to PyPI
(`PYPI_API_TOKEN` secret) and creates the GitHub release. A failing test, or a tag that
doesn't match the version, stops the release.

`examples/` has runnable scripts for common client and analyzer tasks.

## License

MIT
