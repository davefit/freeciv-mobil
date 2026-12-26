"""Kurztest: startet eine Partie und meldet einen Spieler an, wie hinter einem Proxy."""
import asyncio, json, sys, urllib.request
from tornado import httpclient, websocket

BASE = sys.argv[1] if len(sys.argv) > 1 else "localhost:8080"


async def main():
    for path in ("/", "/webclient/", "/bundle.js", "/css/bundle.css", "/app/manifest.json"):
        assert urllib.request.urlopen(f"http://{BASE}{path}").status == 200, path
    start = urllib.request.urlopen(urllib.request.Request(f"http://{BASE}/civclientlauncher", method="POST"))
    assert start.headers["result"] == "success", start.headers["result"]
    port = start.headers["port"]
    url = f"ws://{BASE}/civsocket/{int(port) + 1000}"

    def request(origin):
        return httpclient.HTTPRequest(url, headers={"Origin": origin, "X-Forwarded-Host": "spiel.example"})

    try:
        await websocket.websocket_connect(request("https://fremd.example"))
        raise AssertionError("Fremde Herkunft wurde nicht abgelehnt")
    except httpclient.HTTPClientError as err:
        assert err.code == 403
    ws = await websocket.websocket_connect(request("https://spiel.example"))
    await ws.write_message(json.dumps({
        "pid": 4, "username": "tester", "capability": "+Freeciv.Web.Devel-3.3", "version_label": "-dev",
        "major_version": 3, "minor_version": 1, "patch_version": 90, "port": port, "password": None}))
    while True:
        for packet in json.loads(await asyncio.wait_for(ws.read_message(), 20)):
            if packet["pid"] == 5:
                assert packet["you_can_join"], packet
                print("OK: Anmeldung am Spielserver erfolgreich")
                return

asyncio.run(main())
