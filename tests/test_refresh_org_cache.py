"""refresh_org_cache: partial failures never hide events or destroy cached data."""

from __future__ import annotations

from speedhive.errors import SpeedhiveHTTPError
from speedhive.storage import SpeedhiveStorage
from speedhive.workflows.refresh_org_cache import refresh_org_cache

ORG = 30476


class FakeAPI:
    """Two events with one session each; `fail` names calls that raise."""

    def __init__(self, event_ids=(1, 2), fail=()):
        self.event_ids = list(event_ids)
        self.fail = set(fail)

    def _maybe_fail(self, key):
        if key in self.fail:
            raise SpeedhiveHTTPError(503, b"down")

    def get_organization(self, org_id):
        return {"id": org_id, "name": "Test"}

    def get_championships(self, org_id):
        return []

    def iter_events(self, org_id):
        return iter([{"id": e, "startDate": f"2026-0{e}-01"} for e in self.event_ids])

    def get_event(self, event_id, include_sessions=False):
        self._maybe_fail(("event", event_id))
        return {"id": event_id}

    def get_sessions(self, event_id):
        return [{"id": event_id * 10}]

    def get_session(self, sid):
        return {"id": sid}

    def get_results(self, sid):
        return [{"pos": 1}]

    def get_laps(self, sid):
        self._maybe_fail(("laps", sid))
        return [{"lapTime": "1:00.000"}]

    def get_announcements(self, sid):
        return []

    def get_lap_chart(self, sid):
        return []


def storage(tmp_path):
    return SpeedhiveStorage(tmp_path / "speedhive.db")


def test_a_failed_event_is_retried_by_the_next_incremental_run(tmp_path):
    st = storage(tmp_path)
    first = refresh_org_cache(FakeAPI(fail={("event", 2)}), ORG, "incremental", storage=st)
    assert first["fetched_event_ids"] == [1]
    assert "2" in first["failed_event_ids"]

    second = refresh_org_cache(FakeAPI(), ORG, "incremental", storage=st)
    assert second["fetched_event_ids"] == [1, 2]
    assert second["refreshed_events"] == 1          # only event 2 was fetched again
    assert second["failed_event_ids"] == {}


def test_a_failed_session_keeps_its_cached_laps(tmp_path):
    st = storage(tmp_path)
    refresh_org_cache(FakeAPI(), ORG, "full", storage=st)
    before = st.load_laps_payloads(ORG) if hasattr(st, "load_laps_payloads") else None

    state = refresh_org_cache(FakeAPI(fail={("laps", 10)}), ORG, "full", storage=st)
    assert "1" in state["failed_event_ids"]
    assert state["pruned"] is False                 # a partly failed full run never prunes
    assert 10 in state["cached_session_ids"]        # still known, data untouched
    if before is not None:
        assert st.load_laps_payloads(ORG) == before


def test_max_events_never_prunes_the_rest_of_the_cache(tmp_path):
    st = storage(tmp_path)
    refresh_org_cache(FakeAPI(event_ids=(1, 2, 3)), ORG, "full", storage=st)
    state = refresh_org_cache(FakeAPI(event_ids=(1, 2, 3)), ORG, "full", max_events=1, storage=st)
    assert state["pruned"] is False
    assert state["removed_event_dirs"] == 0
    assert state["removed_session_dirs"] == 0


def test_a_clean_full_run_still_prunes_events_gone_upstream(tmp_path):
    st = storage(tmp_path)
    refresh_org_cache(FakeAPI(event_ids=(1, 2)), ORG, "full", storage=st)
    state = refresh_org_cache(FakeAPI(event_ids=(1,)), ORG, "full", storage=st)
    assert state["pruned"] is True
    assert state["removed_event_dirs"] >= 1


def test_a_network_error_is_recorded_not_fatal(tmp_path):
    import httpx

    class Flaky(FakeAPI):
        def get_event(self, event_id, include_sessions=False):
            if event_id == 2:
                raise httpx.ConnectTimeout("timed out")
            return super().get_event(event_id, include_sessions)

    state = refresh_org_cache(Flaky(), ORG, "incremental", storage=storage(tmp_path))
    assert state["fetched_event_ids"] == [1]
    assert "2" in state["failed_event_ids"]


def test_a_capped_incremental_run_keeps_earlier_events_fetched(tmp_path):
    st = storage(tmp_path)
    refresh_org_cache(FakeAPI(event_ids=(1, 2, 3)), ORG, "incremental", storage=st)
    refresh_org_cache(FakeAPI(event_ids=(1, 2, 3)), ORG, "incremental", max_events=1, storage=st)
    third = refresh_org_cache(FakeAPI(event_ids=(1, 2, 3)), ORG, "incremental", storage=st)
    assert third["refreshed_events"] == 0        # nothing re-downloaded after the capped run


def test_an_event_that_always_fails_is_given_up_after_three_runs(tmp_path):
    from speedhive.workflows.refresh_org_cache import MAX_EVENT_ATTEMPTS

    st = storage(tmp_path)
    api = FakeAPI(fail={("event", 2)})
    for run in range(1, MAX_EVENT_ATTEMPTS + 1):
        state = refresh_org_cache(api, ORG, "incremental", storage=st)
    assert state["abandoned_event_ids"] == [2]
    assert state["failed_event_ids"] == {}        # no longer forces a sync or exit 1
    assert 2 in state["fetched_event_ids"]
    again = refresh_org_cache(api, ORG, "incremental", storage=st)
    assert again["refreshed_events"] == 0          # not retried every run


def test_progress_is_reported_and_stop_saves_what_was_fetched(tmp_path):
    st = storage(tmp_path)
    phases = []

    def progress(phase, **fields):
        phases.append((phase, fields))

    def should_stop():
        # stop once the first session has been saved
        return any(p == "Importing sessions" and "sessions_done" in f and f["sessions_done"] >= 1 for p, f in phases)

    state = refresh_org_cache(FakeAPI(), ORG, "full", storage=st, progress=progress, should_stop=should_stop)
    assert state["stopped"] is True
    assert state["pruned"] is False
    assert state["fetched_event_ids"] == [1]       # event 1 finished before the stop
    assert any(p == "Importing events" and f.get("events_total") == 2 for p, f in phases)

    resumed = refresh_org_cache(FakeAPI(), ORG, "incremental", storage=st)
    assert resumed["refreshed_events"] == 1         # only the unfinished event 2
    assert resumed["fetched_event_ids"] == [1, 2]
