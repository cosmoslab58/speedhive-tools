"""Tests for the SpeedhiveClient wrapper."""
import pytest
from unittest.mock import Mock

from speedhive.client import AuthenticatedClient, Client
from speedhive.wrapper import SpeedhiveClient


class TestSpeedhiveClientInit:
    """Test SpeedhiveClient initialization."""

    def test_default_init(self):
        sc = SpeedhiveClient.create()
        assert isinstance(sc.client, Client)
        assert sc.client.base_url == "https://api2.mylaps.com"

    def test_custom_base_url(self):
        sc = SpeedhiveClient.create(base_url="https://custom.api.com")
        assert sc.client.base_url == "https://custom.api.com"

    def test_with_token(self):
        sc = SpeedhiveClient.create(token="test_token")
        assert isinstance(sc.client, AuthenticatedClient)
        assert sc.client.token == "test_token"


class TestSpeedhiveClientMethods:
    """Test SpeedhiveClient methods exist and have proper signatures."""

    def test_has_get_organization_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_organization")
        assert callable(sc.get_organization)

    def test_has_get_events_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_events")
        assert callable(sc.get_events)

    def test_has_iter_events_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "iter_events")
        assert callable(sc.iter_events)

    def test_has_get_event_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_event")
        assert callable(sc.get_event)

    def test_has_get_sessions_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_sessions")
        assert callable(sc.get_sessions)

    def test_has_get_session_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_session")
        assert callable(sc.get_session)

    def test_has_get_laps_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_laps")
        assert callable(sc.get_laps)

    def test_has_get_results_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_results")
        assert callable(sc.get_results)

    def test_has_get_announcements_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_announcements")
        assert callable(sc.get_announcements)

    def test_has_get_lap_chart_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_lap_chart")
        assert callable(sc.get_lap_chart)

    def test_has_get_championships_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_championships")
        assert callable(sc.get_championships)

    def test_has_get_championship_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_championship")
        assert callable(sc.get_championship)

    def test_has_get_server_time_method(self):
        sc = SpeedhiveClient.create()
        assert hasattr(sc, "get_server_time")
        assert callable(sc.get_server_time)


class TestSpeedhiveClientParseResponse:
    """Test response parsing logic."""

    def test_parse_response_with_empty_content(self):
        mock_response = Mock()
        mock_response.content = None
        result = SpeedhiveClient._parse_response(mock_response)
        assert result is None

    def test_parse_response_with_json_list(self):
        mock_response = Mock()
        mock_response.content = b'[{"id": 1}, {"id": 2}]'
        result = SpeedhiveClient._parse_response(mock_response)
        assert result == [{"id": 1}, {"id": 2}]

    def test_parse_response_with_json_dict(self):
        mock_response = Mock()
        mock_response.content = b'{"name": "test", "value": 123}'
        result = SpeedhiveClient._parse_response(mock_response)
        assert result == {"name": "test", "value": 123}


    def _real(self, status, content):
        from http import HTTPStatus
        from speedhive.generated.types import Response

        return Response(status_code=HTTPStatus(status), content=content, headers={}, parsed=None)

    def test_an_http_error_raises_a_speedhive_error_not_attributeerror(self):
        import pytest
        from speedhive.errors import SpeedhiveHTTPError

        with pytest.raises(SpeedhiveHTTPError) as e:
            SpeedhiveClient._parse_response(self._real(404, b"not found"))
        assert e.value.status_code == 404

    def test_a_non_json_2xx_body_raises_instead_of_becoming_empty(self):
        import pytest
        from speedhive.errors import SpeedhiveResponseError

        with pytest.raises(SpeedhiveResponseError):
            SpeedhiveClient._parse_response(self._real(200, b"<html>maintenance</html>"))

    def test_the_generated_unexpected_status_is_the_exported_one(self):
        import speedhive
        from speedhive.generated.errors import UnexpectedStatus

        assert speedhive.UnexpectedStatus is UnexpectedStatus

    def test_the_unset_sentinel_is_the_generated_one(self):
        import speedhive
        from speedhive.generated.types import UNSET

        assert speedhive.UNSET is UNSET


class TestNDJSONToSQLite:
    """Test the SQLite extractor."""

    def test_ndjson_to_sqlite_exists(self):
        import importlib

        modname = "speedhive.workflows.import_sqlite_dump"
        try:
            importlib.import_module(modname)
        except Exception as exc:  # pragma: no cover - test should fail if import fails
            pytest.fail(f"Could not import {modname}: {exc}")

    def test_ndjson_to_sqlite_has_main(self):
        import importlib
        import inspect

        mod = importlib.import_module("speedhive.workflows.import_sqlite_dump")
        # ensure at least the module exposes a callable main function
        assert hasattr(mod, "main") and inspect.isfunction(mod.main)
