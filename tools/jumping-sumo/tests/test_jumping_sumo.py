import asyncio
import hashlib
import json
import math
import struct
import threading
import time

import pytest
from starlette.testclient import TestClient

from jumping_sumo import clip, link as wire
from jumping_sumo import serve
from jumping_sumo.pilot import Failed, Pilot
from jumping_sumo.sim import PICTURE, Simulator

V, CAPS = "io.modelcontextprotocol/protocolVersion", "io.modelcontextprotocol/clientCapabilities"
INFO = "io.modelcontextprotocol/clientInfo"


def until(true, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture
def pilot(sim):
    p = Pilot(sim)
    yield p
    p.close()


def moving(sim):
    return sim.pcmd[1] != 0 or sim.pcmd[2] != 0


# --- the wire, against bytes written out by hand from Parrot's definitions


def test_bytes_of_commands_and_frames():
    assert wire.command(wire.SUMO, 0, 0, "Bbb", 1, 50, -20) == bytes([3, 0, 0, 0, 1, 50, 236])
    assert wire.command(wire.SUMO, 2, 3, "I", 1) == bytes([3, 2, 3, 0, 1, 0, 0, 0])
    two = bytes([2, 127, 9, 8, 0, 0, 0, 65]) + bytes([4, 126, 1, 7, 0, 0, 0])
    assert list(wire.frames(two)) == [(2, 127, 9, b"A"), (4, 126, 1, b"")]
    assert list(wire.frames(bytes([2, 127, 9, 200, 0, 0, 0, 65]))) == []  # cut short
    assert list(wire.frames(bytes(7))) == []                             # a size of 0


def test_events():
    assert wire.decode(bytes([0, 5, 1, 0, 42])) == {"batteryPercent": 42}
    assert wire.decode(bytes([3, 1, 0, 0, 2, 0, 0, 0])) == {"posture": "kicker"}
    assert wire.decode(bytes([3, 1, 2, 0, 0, 0, 0x80])) == {"speed": 0, "speedCmPerS": None}
    assert wire.decode(b"\x03\x01") == wire.decode(bytes([9, 9, 9, 9])) == wire.decode(bytes([3, 1, 0, 0])) == {}


def test_video_out_of_order_and_its_acknowledgement():
    v = wire.Video()
    part = lambda i, data: struct.pack("<HBBB", 7, 0, i, 3) + data  # noqa: E731
    v.add(part(2, b"c"))
    number, high, low = struct.unpack("<HQQ", v.add(part(0, b"\xff\xd8a")))
    assert (number, high, low & 0b111) == (7, 2**64 - 1, 0b101) and v.count == 0
    v.add(part(1, b"b"))
    v.add(part(1, b"b"))
    assert (v.count, v.jpeg) == (1, b"\xff\xd8abc")


# --- piloting the simulated drone


def test_status(pilot, sim):
    s = pilot.status()
    assert s["connected"] and s["simulated"] and s["batteryPercent"] == 87
    assert (s["posture"], s["name"], s["software"]) == ("standing", "JumpingSumo-sim", "sim")
    assert until(lambda: sim.pongs > 1)


def test_drive_goes_and_ends(pilot, sim):
    began = time.monotonic()
    r = pilot.drive(40, 0.5, 10)
    assert r["done"] and "speed" not in r
    assert 0.45 < time.monotonic() - began < 1.5
    assert (1, 40, 10) in sim.told("pcmd")
    assert until(lambda: not moving(sim)) and sim.x > 0.1


def test_the_link_ends_a_drive_by_itself(pilot, sim):
    pilot.link().pilot(50, 0, 0.3)  # and nobody waits for it
    assert until(lambda: moving(sim))
    assert until(lambda: not moving(sim), 1)


def test_stop_ends_a_drive(pilot, sim):
    pilot.status()
    out = []
    t = threading.Thread(target=lambda: out.append(pilot.drive(50, 8)))
    t.start()
    assert until(lambda: moving(sim))
    with pytest.raises(Failed) as e:
        pilot.turn(90)
    assert e.value.cls == "transient"
    began = time.monotonic()
    assert pilot.stop()["stopped"]
    t.join(2)
    assert time.monotonic() - began < 1 and out[0]["done"] is False
    assert until(lambda: not moving(sim)) and sim.told("animation") == [(0,)]


def moved_spans(sim):
    """How many runs of moving PCMDs the simulator was told, with a halt between each."""
    runs, moving = 0, False
    for _, speed, turn in sim.told("pcmd"):
        if (speed or turn) and not moving:
            runs += 1
        moving = bool(speed or turn)
    return runs


def test_steer_goes_on_without_a_halt_and_stops_by_itself(pilot, sim):
    began = time.monotonic()
    # Longer than its first picture takes, as dark frames are skipped first, on a busy computer too.
    state, jpeg = pilot.steer(20, 3.0)
    assert jpeg == PICTURE.read_bytes() and state["steering"] and time.monotonic() - began < 3
    for turn in (10, -10, 0):
        time.sleep(0.4)
        state, jpeg = pilot.steer(20, 1.0, turn)
        assert jpeg == PICTURE.read_bytes()
    assert sim.pcmd[1:] == (20, 0) and moved_spans(sim) == 1
    assert until(lambda: sim.pcmd[1:] == (0, 0))  # No steer came: it stopped by itself.
    assert until(lambda: not pilot._watching and pilot._steering is None)
    assert sim.told("video")[-1:] == [(0,)] and pilot.drive(10, 0.2)["done"]


def test_a_steer_turns_briefly_then_goes_straight(pilot, sim):
    pilot.steer(20, 3.0, 30)
    assert until(lambda: sim.pcmd[1:] == (20, 0))  # The turn was a pulse, and it goes on straight.
    assert (20, 30) in [m[1:] for m in sim.told("pcmd")] and pilot._steering is not None
    pilot.steer(20, 3.0)  # A steer with no turn starts none.
    assert sim.pcmd[1:] == (20, 0) and moved_spans(sim) == 1
    pilot.stop()


def test_a_steering_lifts_the_spring_off_the_floor(pilot, sim):
    pilot.posture("jumper")
    pilot.steer(20, 1.0)
    assert sim.told("posture")[-1:] == [(2,)] and pilot.status()["posture"] == "kicker"
    # The real drone flips round as it lifts the spring: half a turn brings it back.
    assert sim.told("turn") == [(pytest.approx(math.pi, abs=1e-4),)]
    pilot.stop()
    assert until(lambda: pilot._steering is None)
    pilot.steer(20, 0.3)  # Already in kicker: nothing more to do.
    assert len(sim.told("posture")) == 2


def test_stop_ends_a_steering_and_another_move_waits_for_it(pilot, sim):
    pilot.steer(20, 3.0)
    with pytest.raises(Failed) as e:
        pilot.drive(10, 0.2)
    assert e.value.cls == "transient"
    assert pilot.stop()["stopped"] and sim.pcmd[1:] == (0, 0)
    assert until(lambda: pilot._steering is None and not pilot._watching)
    assert pilot.steer(20, 0.3)[0]["steering"] and until(lambda: pilot._steering is None)


def test_moves(pilot, sim):
    pilot.turn(90)
    assert sim.told("turn")[0][0] == pytest.approx(1.5708, abs=1e-4)
    assert pilot.posture("kicker")["posture"] == "kicker"
    assert pilot.jump("high")["jumpLoad"] == "unloaded" and sim.told("jump") == [(1,)]


def test_a_lost_acknowledgement_moves_once(pilot, sim):
    pilot.status()
    sim.drop_acks = 2
    pilot.turn(10)
    assert len(sim.told("turn")) == 1


def test_a_drone_that_goes_silent_fails_the_move(pilot, sim):
    pilot.status()
    threading.Timer(0.3, lambda: setattr(sim, "muted", True)).start()
    with pytest.raises(Failed) as e:
        pilot.drive(20, 9)
    assert e.value.cls == "transient"


def test_no_drone_and_a_taken_drone():
    s = Simulator(refuse=True)
    p = Pilot(s)
    assert "another controller" in p.status()["why"]
    s.close()
    assert p.status()["connected"] is False
    assert p.stop()["connected"] is False


def test_a_stream_left_on_is_switched_off(sim):
    sim.streaming = True  # As a controller that went away without ending it leaves the drone.
    p = Pilot(sim)
    try:
        assert p.status()["connected"] and sim.told("video") == [(1,), (0,)] and not sim.streaming
    finally:
        p.close()


def test_look(pilot, sim):
    assert pilot.look() == PICTURE.read_bytes()
    assert sim.told("video") == [(1,), (0,), (1,), (0,)] and sim.video_acks


def frames_in(avi):
    """The JPEGs an AVI holds, as its index names them, after checking its outline."""
    assert avi[:4] == b"RIFF" and avi[8:12] == b"AVI " and struct.unpack_from("<I", avi, 4)[0] == len(avi) - 8
    movi, idx = avi.index(b"movi"), avi.index(b"idx1")
    (count,) = struct.unpack_from("<I", avi, avi.index(b"avih") + 8 + 16)
    entries = [struct.unpack_from("<4sIII", avi, idx + 8 + 16 * i) for i in range(count)]
    assert struct.unpack_from("<I", avi, idx + 4)[0] == 16 * count
    return [avi[movi + offset + 8:movi + offset + 8 + size] for _, _, offset, size in entries]


def test_a_clip_holds_its_frames():
    jpeg = PICTURE.read_bytes()
    assert clip.size_of(jpeg) == (640, 480)
    odd = jpeg + b"\0"  # An odd length is padded in the file, and not in the frame.
    assert frames_in(clip.avi([jpeg, odd, jpeg], 15)) == [jpeg, odd, jpeg]
    with pytest.raises(ValueError):
        clip.avi([], 15)


def test_record(pilot, sim):
    frames, took = pilot.record(1.5)
    assert 1.5 <= took < 2.5 and 10 <= len(frames) <= 20 and set(frames) == {PICTURE.read_bytes()}
    assert sim.told("video") == [(1,), (0,), (1,), (0,)] and not pilot._watching
    assert all(speed == turn == 0 for _, speed, turn in sim.told("pcmd"))


def test_record_beside_a_move(pilot, sim):
    got = {}
    t = threading.Thread(target=lambda: got.update(r=pilot.record(1.5)))
    t.start()
    assert pilot.drive(20, 0.5)["done"] and t.is_alive()
    t.join()
    assert len(got["r"][0]) >= 10


# --- the server


@pytest.fixture
def client(pilot):
    with TestClient(serve.app_of(serve.Service(pilot)), base_url="http://127.0.0.1:8790") as c:
        yield c


def ask(client, method, key=None, headers=None, **params):
    meta = {V: "2026-07-28", CAPS: {}, INFO: {"name": "test", "version": "1"}}
    if key:
        meta[serve.KEY] = key
    more = {"Mcp-Name": params.get("name") or params.get("uri")} if method != "tools/list" else {}
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": dict(params, _meta=meta)},
                    headers={"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28",
                             "Mcp-Method": method, **more, **(headers or {})})
    text = r.text
    if text.startswith(("event:", "data:")):
        text = next(line[5:] for line in text.splitlines() if line.startswith("data:") and len(line) > 6)
    return json.loads(text)


def test_calls_over_http(client, sim):
    assert {t["name"] for t in ask(client, "tools/list")["result"]["tools"]} == set(serve.TOOLS)
    r = ask(client, "tools/call", name="look", arguments={})["result"]
    named = r["structuredContent"]["picture"]
    got = client.get("/mcp/artifacts/" + named["artifact"][7:]).content
    assert "sha256:" + hashlib.sha256(got).hexdigest() == named["artifact"] and len(got) == named["bytes"]
    assert r["content"][1]["type"] == "image"
    got = client.get("/mcp/artifacts/" + named["artifact"][7:])
    assert got.headers["content-type"] == "image/jpeg"
    r = ask(client, "tools/call", name="steer", arguments={"speed": 20, "seconds": 0.5})["result"]
    assert r["structuredContent"]["steering"] and r["content"][1]["type"] == "image"
    assert client.get("/mcp/artifacts/" + r["structuredContent"]["picture"]["artifact"][7:]).status_code == 200
    r = ask(client, "tools/call", name="record", arguments={"seconds": 1})["result"]
    told = r["structuredContent"]
    got = client.get("/mcp/artifacts/" + told["clip"]["artifact"][7:])
    assert got.headers["content-type"] == clip.MEDIA_TYPE == told["clip"]["mediaType"]
    assert len(frames_in(got.content)) == told["frames"] >= 5 and told["simulated"] is True
    assert client.put("/mcp/artifacts/" + "0" * 64, content=b"x").status_code == 400


def test_a_call_sent_again_moves_once(client, sim):
    a = ask(client, "tools/call", key="k1", name="turn", arguments={"degrees": 5})
    b = ask(client, "tools/call", key="k1", name="turn", arguments={"degrees": 5})
    assert a["result"] == b["result"] and len(sim.told("turn")) == 1
    c = ask(client, "tools/call", key="k1", name="turn", arguments={"degrees": 6})
    assert c["result"]["isError"] and len(sim.told("turn")) == 1


@pytest.mark.parametrize("name, arguments", [
    ("drive", {"speed": 101, "seconds": 1}), ("drive", {"speed": 10, "seconds": 11}),
    ("drive", {"speed": 10, "seconds": 0}), ("drive", {"speed": 10}), ("drive", {"speed": "10", "seconds": 1}),
    ("drive", {"speed": True, "seconds": 1}), ("drive", {"speed": 1.5, "seconds": 1}),
    ("drive", {"speed": 10, "seconds": float("nan")}), ("turn", {"degrees": 400}), ("jump", {"type": "up"}),
    ("animate", {"animation": "stop"}), ("status", {"x": 1}), ("record", {"seconds": 31}),
    ("record", {"seconds": 0}), ("record", {}), ("steer", {"speed": 20, "seconds": 6}),
    ("steer", {"speed": 20})])
def test_what_is_refused_moves_nothing(pilot, sim, name, arguments):
    r = serve.Service(pilot).call(name, arguments)
    assert r["isError"] and r["_meta"][serve.CLASS] == "underspecified" and not sim.log


def test_a_client_that_goes_away_stops_its_move(pilot, sim):
    import anyio
    server = serve.server_of(serve.Service(pilot))
    pilot.status()

    class Ctx:
        params = {}

    class Params:
        name, arguments = "drive", {"speed": 30, "seconds": 9}

    async def main():
        with anyio.move_on_after(0.5):
            await server._request_handlers["tools/call"].handler(Ctx, Params)

    asyncio.run(main())
    assert sim.told("pcmd") and until(lambda: not moving(sim), 1)


def test_the_token(pilot):
    with TestClient(serve.app_of(serve.Service(pilot), token="t"), base_url="http://127.0.0.1:8790") as c:
        assert c.post("/mcp", json={}).status_code == c.get("/mcp/artifacts/" + "0" * 64).status_code == 401
        assert "result" in ask(c, "tools/list", headers={"Authorization": "Bearer t"})


def test_no_open_address_without_a_token(monkeypatch):
    monkeypatch.delenv("JUMPING_SUMO_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        serve.main(["serve", "--http", "0.0.0.0:1"])


# --- the live view, through a real server: a browser holds its stream open, and closes it


@pytest.fixture
def served(pilot):
    import socket
    import uvicorn
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(serve.app_of(serve.Service(pilot)), host="127.0.0.1", port=port,
                                           log_level="warning", timeout_graceful_shutdown=1))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    assert until(lambda: server.started)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(5)


def frames_of(url, n):
    import httpx
    got = b""
    with httpx.stream("GET", url + "/video.mjpg", timeout=5) as r:
        assert r.headers["content-type"].startswith("multipart/x-mixed-replace")
        for chunk in r.iter_bytes():
            got += chunk
            if got.count(b"--frame") > n:
                break
    return got


def test_the_live_view(served, sim, pilot):
    import httpx
    assert 'src="video.mjpg"' in httpx.get(served + "/video").text
    got = frames_of(served, 3)
    assert got.count(PICTURE.read_bytes()) >= 3 and b"Content-Type: image/jpeg" in got
    # Closing the page stops the camera.
    assert until(lambda: sim.told("video")[-1:] == [(0,)])
    assert until(lambda: not pilot._watching)


def test_look_leaves_a_watched_stream_on(served, sim, pilot):
    import httpx
    with httpx.stream("GET", served + "/video.mjpg", timeout=5) as r:
        stream = r.iter_bytes()
        next(stream)
        assert pilot.look() == PICTURE.read_bytes()
        assert sim.told("video") == [(1,), (0,), (1,)] and sim.streaming
        before = len(b"".join(next(stream) for _ in range(5)))
        assert before > 0
    assert until(lambda: sim.told("video") == [(1,), (0,), (1,), (0,)])


def test_no_drone_no_stream(monkeypatch):
    s = Simulator(refuse=True)
    with TestClient(serve.app_of(serve.Service(Pilot(s)))) as c:
        r = c.get("/video.mjpg")
        assert r.status_code == 503 and "another controller" in r.text
    s.close()
