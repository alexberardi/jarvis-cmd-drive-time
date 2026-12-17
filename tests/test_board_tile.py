"""The board tile: the declaration passes the SDK's check, and tile_data builds a value tile."""
import types
from unittest.mock import MagicMock, patch

import httpx
import pytest
from jarvis_command_sdk.board_tiles import tile_data_to_dict

import commands.get_drive_time.command as cmd_mod
import drive_time_shared.routing_service as routing
from commands.get_drive_time.command import GetDriveTimeCommand

# Trimmed from a real Directions response, with traffic.
DIRECTIONS = {"status": "OK", "routes": [{"summary": "I-93 S", "legs": [{
    "duration": {"value": 1214, "text": "20 mins"},
    "duration_in_traffic": {"value": 1597, "text": "27 mins"},
    "distance": {"value": 18342, "text": "11.4 mi"},
    "start_address": "Medford, MA, USA", "end_address": "1 Federal St, Boston, MA 02110, USA",
}]}]}
SECRETS = {"GOOGLE_MAPS_API_KEY": "test-key"}


def _ri(home="Medford, MA"):
    return types.SimpleNamespace(home_context={"location": home} if home else None)


def _client(payload=None, error=None):
    client = MagicMock()
    client.__enter__.return_value = client
    if error:
        client.get.side_effect = error
    else:
        client.get.return_value.json.return_value = payload
    return patch.object(routing.httpx, "Client", return_value=client), client


@pytest.fixture
def cmd(monkeypatch):
    monkeypatch.setattr(cmd_mod._storage, "get_secret", lambda k, *a: SECRETS.get(k))
    return GetDriveTimeCommand()


def test_the_declaration_passes_the_sdk_check(cmd):
    tiles = cmd.get_board_tiles()
    assert list(tiles) == ["drive"]
    assert tiles["drive"].shape == "value"
    assert cmd.get_tile_preview(tiles["drive"])["value"] == "23 min"
    with pytest.raises(ValueError):
        tiles["drive"].check_params({})  # destination is required


def test_the_drive_tile_uses_traffic(cmd):
    p, client = _client(DIRECTIONS)
    with p:
        tile = cmd.tile_data("drive", {"destination": "work"}, _ri())
    sent = client.get.call_args.kwargs["params"]
    assert sent["origin"] == "Medford, MA" and sent["destination"] == "work" and "departure_time" in sent
    assert (tile.value, tile.label, tile.detail) == ("27 min", "To work", "11.4 mi · via I-93 S")
    assert tile_data_to_dict(cmd.get_board_tiles()["drive"], tile, cmd.command_name, set())["value"] == "27 min"


def test_the_origin_param_wins(cmd):
    p, client = _client(DIRECTIONS)
    with p:
        cmd.tile_data("drive", {"destination": "work", "origin": "Logan Airport"}, _ri())
    assert client.get.call_args.kwargs["params"]["origin"] == "Logan Airport"


def test_no_route_is_the_tiles_error(cmd):
    p, _ = _client({"status": "ZERO_RESULTS", "routes": []})
    with p, pytest.raises(ValueError, match="No driving route"):
        cmd.tile_data("drive", {"destination": "Atlantis"}, _ri())


def test_an_http_failure_is_the_tiles_error(cmd):
    p, _ = _client(error=httpx.ConnectError("down"))
    with p, pytest.raises(ValueError, match="No driving route"):
        cmd.tile_data("drive", {"destination": "work"}, _ri())


def test_no_key_is_the_tiles_error(cmd):
    with patch.dict(SECRETS, clear=True), pytest.raises(ValueError, match="API key"):
        cmd.tile_data("drive", {"destination": "work"}, _ri())


def test_no_home_is_the_tiles_error(cmd):
    with pytest.raises(ValueError, match="No home location"):
        cmd.tile_data("drive", {"destination": "work"}, _ri(home=None))
