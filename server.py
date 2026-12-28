#!/usr/bin/env python3
"""Freeciv mobil: schlanker Ein-Prozess-Server fuer Freeciv-web.

Ersetzt nginx, Tomcat, MariaDB, publite2 und freeciv-proxy des Originals:
  * liefert den Browser-Client aus (JS/CSS werden beim Abruf gebuendelt,
    Aenderungen sind nach einem Neuladen der Seite sichtbar)
  * startet pro Partie einen Freeciv-C-Server
  * leitet WebSocket-Nachrichten an diesen weiter

Abgeleitet von Freeciv-web (https://github.com/freeciv/freeciv-web).
Lizenz: GNU AGPL v3 oder neuer, siehe LICENSE.txt.
"""
import asyncio, hashlib, hmac, json, logging, os, re, secrets, socket, struct, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlparse
from tornado import web, websocket, httpserver
import chronik

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
SAVES = Path(os.environ.get("SAVES_DIR", BASE / "saves")).resolve()
RULESETS = Path(os.environ.get("RULESET_DIR", BASE / "rulesets")).resolve()
SCENARIOS = BASE / "scenarios"
STATISTIK = SAVES / "_statistik"
SERVER_BIN = os.environ.get("FREECIV_BIN", "freeciv-web")
PORT = int(os.environ.get("PORT", "8080"))
PASSWORD = os.environ.get("FREECIV_PASSWORD", "")
IDLE_SECONDS = int(os.environ.get("IDLE_SECONDS", "3600"))
MAX_GAMES = int(os.environ.get("MAX_GAMES", "4"))
KEEP_AUTOSAVES = int(os.environ.get("KEEP_AUTOSAVES", "15"))      # je Partie
END_TURN = int(os.environ.get("END_TURN", "400"))                 # nur nach dem Tod des Spielers

log = logging.getLogger("freeciv-mobil")
games = {}          # Port -> Popen, aelteste zuerst
players = {}        # Port -> Zahl der verbundenen Browser
sockets = set()     # offene Verbindungen mit Spielserver
finishing = set()   # Ports, deren Partie ohne Menschen zu Ende laeuft
chronicles = {}     # Port -> Chronik der laufenden Partie
recording = set()   # Ports, in denen das Chronik-Skript laeuft
SESSION = secrets.token_hex(32)
SAVE_RE = re.compile(r"\.sav(\.(xz|zst|gz|bz2))?$")
TURN_RE = re.compile(r"-T\d+-.*$")
PID_RE = re.compile(r'"pid":\s*(\d+)')
USER_RE = re.compile(r"[a-z][a-z0-9]{2,30}")

# ---------------------------------------------------------------- Spielserver

def running():
    for port, proc in list(games.items()):
        if proc.poll() is not None:
            log.info("Partie auf Port %s beendet (%s)", port, proc.returncode)
            del games[port]
            if port in chronicles:
                keep_chronicle(chronicles.pop(port))
    return games


def console(port, *lines):
    """Befehle an die Konsole des Spielservers geben (volle Rechte, anders als der Browser)."""
    try:
        games[port].stdin.write("".join(line + "\n" for line in lines).encode())
    except (KeyError, OSError) as err:
        log.warning("Konsole von Port %s nicht erreichbar: %r", port, err)


def name_saves(port, loaded=None):
    """Eigener Name (Startzeit in UTC) je Partie, damit keine die Spielstaende einer anderen ueberschreibt."""
    name = time.strftime(f"partie-%Y%m%d-%H%M%S-{port}", time.gmtime())
    console(port, f"set savename {name}")
    chronicles[port].benenne(name, loaded)


def keep_chronicle(c):
    try:
        c.speichere()
    except OSError as err:
        log.warning("Statistik nicht gespeichert: %s", err)


def start_chronicle(port):
    """Skript laden, das Ereignisse und Werte aller Voelker ins Protokoll schreibt."""
    if port not in recording:
        recording.add(port)
        console(port, f"lua file {BASE / 'config' / 'chronik.lua'}")


def finish_game(port, turn):
    """Kein Mensch lebt mehr: Der Spielserver wuerde ewig warten. Mit Zeitlimit spielen die KI-Voelker weiter."""
    if port in finishing:
        return
    finishing.add(port)
    end = max(END_TURN, turn + 50)
    log.info("Spieler auf Port %s besiegt (Runde %s), Partie laeuft bis Runde %s weiter", port, turn, end)
    console(port, f"set endturn {end}", "set timeout 1")


def free_port():
    for port in range(6000, 6100):
        if port in games:
            continue
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
    raise RuntimeError("kein freier Port")


async def make_room():
    """Verlassene Partien beenden, aelteste zuerst. Der Autosave jeder Runde bleibt erhalten."""
    for port in [p for p in running() if not players.get(p)]:
        if len(running()) < MAX_GAMES:
            return
        proc = games[port]
        log.info("Beende verlassene Partie auf Port %s", port)
        proc.terminate()
        for _ in range(30):
            if proc.poll() is not None:
                break
            await asyncio.sleep(0.1)
        else:
            proc.kill()
            await asyncio.sleep(0.1)
    if len(running()) >= MAX_GAMES:
        raise RuntimeError("Zu viele laufende Partien")


async def start_game():
    await make_room()
    port = free_port()
    (BASE / "logs").mkdir(exist_ok=True)
    env = dict(os.environ,
               FREECIV_DATA_PATH=str(RULESETS),
               FREECIV_SAVE_PATH=str(SAVES),
               FREECIV_SCENARIO_PATH=str(SCENARIOS))
    env.pop("FREECIV_PASSWORD", None)
    with open(BASE / "logs" / f"game-{port}.log", "wb") as out:
        games[port] = subprocess.Popen(
            [SERVER_BIN, "--debug", "2", "--port", str(port), "--bind", "127.0.0.1",
             "--Announce", "none", "--exit-on-end", "--quitidle", str(IDLE_SECONDS),
             "--type", "singleplayer", "--read", str(BASE / "config" / "game.serv"),
             "--saves", str(SAVES), "--scenarios", str(SCENARIOS)],
            stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT,
            env=env, cwd=BASE, bufsize=0)
    finishing.discard(port)
    recording.discard(port)
    chronicles[port] = chronik.Chronik(BASE / "logs" / f"game-{port}.log", STATISTIK)
    for _ in range(100):
        if games[port].poll() is not None:
            break
        try:
            _, w = await asyncio.open_connection("127.0.0.1", port)
            w.close()
            name_saves(port)
            return port
        except OSError:
            await asyncio.sleep(0.1)
    raise RuntimeError(f"Spielserver startet nicht, siehe logs/game-{port}.log")


def prune_autosaves():
    """Je Partie nur die neuesten Spielstaende behalten."""
    autos = sorted((f for f in SAVES.iterdir() if f.is_file() and SAVE_RE.search(f.name)),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    kept = {}
    for f in autos:
        game = TURN_RE.sub("", f.name)
        kept[game] = kept.get(game, 0) + 1
        if kept[game] > KEEP_AUTOSAVES:
            f.unlink(missing_ok=True)

# ---------------------------------------------------------------- Webseiten

class Base(web.RequestHandler):
    def set_default_headers(self):
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("Referrer-Policy", "same-origin")

    def get_current_user(self):
        if not PASSWORD:
            return "offen"
        return self.get_signed_cookie("fc", max_age_days=30)

    def prepare(self):
        if not self.current_user:
            if self.request.method == "GET" and self.request.path in ("/", "/webclient/"):
                self.redirect("/login")
            else:
                self.send_error(403)


LOGIN = """<!DOCTYPE html><html lang=de><meta name=viewport content="width=device-width">
<title>Freeciv</title>
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta name="apple-mobile-web-app-title" content="Freeciv">
<meta name="theme-color" content="#1d2b1f">
<link rel="apple-touch-icon" href="/app/icon-180.png">
<link rel="icon" href="/app/icon-192.png">
<link rel="manifest" crossorigin="use-credentials" href="/app/manifest.json">
<script>if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(function () {});</script>
<style>body{font:18px system-ui;background:#1d2b1f;color:#eee;display:grid;
place-items:center;height:90vh}input,button{font:inherit;padding:.6em;margin:.3em 0;width:100%%;
box-sizing:border-box}</style><form method=post><h1>Freeciv</h1><p>%s</p>
<label>Passwort<input type=password name=pw autofocus></label><button>Anmelden</button></form>"""


class Login(Base):
    def prepare(self):
        pass

    def get(self):
        self.write(LOGIN % "")

    async def post(self):
        if PASSWORD and hmac.compare_digest(self.get_body_argument("pw", "").encode(), PASSWORD.encode()):
            self.set_signed_cookie("fc", "ok", httponly=True, samesite="Lax")
            return self.redirect("/")
        await asyncio.sleep(1)
        self.write(LOGIN % "Das Passwort stimmt nicht.")


class Home(Base):
    def get(self):
        self.write((WEB / "start.html").read_text("utf-8"))


def read(rel):
    return (WEB / rel).read_text("utf-8", errors="replace")


def js_files():
    """Gleiche Reihenfolge wie im Original-Build (pom.xml), danach die Mods."""
    js = WEB / "javascript"
    skip = {js / "libs" / n for n in ("jquery.min.js", "hammer.min.js", "gif.worker.js")}
    skip |= {js / "2dcanvas" / n for n in ("tileset_config_amplio2.js", "tileset_spec_amplio2.js")}
    order = [js / "libs/EventAggregator.js", js / "handlebars.runtime.js"]
    for pattern in ("*.js", "libs/*.js", "2dcanvas/*.js", "webgl/*.js"):
        order += sorted(js.glob(pattern))
    order += sorted((BASE / "mods").glob("*.js"))
    seen = set()
    return [f for f in order if f.is_file() and f not in skip and not (f in seen or seen.add(f))]


CSS = ["jquery-ui.min", "sweetalert", "bluecurve", "fg.menu", "theme.dark", "jquery.mCustomScrollbar",
       "jquery.contextMenu.min", "morris", "spectrum", "pregame", "civclient"]


class Bundle(Base):
    def get(self, kind):
        if kind == "js":
            self.set_header("Content-Type", "text/javascript; charset=utf-8")
            parts = [f"\n;/* {f.name} */\n" + f.read_text("utf-8", errors="replace") for f in js_files()]
        else:
            self.set_header("Content-Type", "text/css; charset=utf-8")
            files = [WEB / "css" / (n + ".css") for n in CSS] + sorted((BASE / "mods").glob("*.css"))
            parts = [f.read_text("utf-8", errors="replace") for f in files]
        self.set_header("Cache-Control", "no-cache")
        self.write("\n".join(parts))


def expand_jsp(name):
    text = re.sub(r"<%--.*?--%>", "", read("webclient/" + name), flags=re.S)
    return re.sub(r'<jsp:include page="([\w.]+)"[^>]*/>', lambda m: expand_jsp(m[1]), text)


class Client(Base):
    def get(self):
        page = read("client.html")
        page = page.replace("{{PREGAME}}", expand_jsp("pregame.jsp")).replace("{{GAME}}", expand_jsp("game.jsp"))
        self.set_header("Cache-Control", "no-cache")
        self.write(page)


class Launcher(Base):
    async def post(self):
        try:
            port = self.get_query_argument("civserverport", None)
            port = int(port) if port else await start_game()
            if port not in running():
                raise RuntimeError("Diese Partie laeuft nicht mehr")
            self.set_header("port", str(port))
            self.set_header("result", "success")
            self.write("success")
        except (RuntimeError, ValueError, OSError) as err:
            log.warning("Start fehlgeschlagen: %s", err)
            self.set_header("result", str(err))
            self.set_status(503)


class Alive(Base):
    """Laeuft die Partie noch? Fuer das Wiederverbinden nach der Bildschirmsperre."""
    def get(self, port):
        self.write({"alive": int(port) in running()})


class Statistics(Base):
    """Chronik einer laufenden (Port) oder frueheren Partie (Name)."""
    def get(self, key):
        if key.isdigit() and int(key) in chronicles:
            c = chronicles[int(key)]
            c.lies()
            return self.write(c.d)
        d = chronik.lade(STATISTIK, key)
        self.write(d) if d else self.send_error(404)


class HallOfFame(Base):
    def get(self):
        self.write({"partien": chronik.ruhmeshalle(STATISTIK)})


class SaveList(Base):
    def post(self):
        user = self.get_query_argument("username", "").lower()
        if not USER_RE.fullmatch(user):
            return self.send_error(400)
        prune_autosaves()
        found = [f for d in (SAVES / user, SAVES) if d.is_dir() for f in d.iterdir()
                 if f.is_file() and SAVE_RE.search(f.name)]
        found.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        self.write(";".join(SAVE_RE.sub("", f.name) for f in found) + ";")


class Update(Base):
    """Neueste Fassung aus dem Repository holen (Knopf auf der Startseite)."""
    async def post(self):
        # Eigener Kopf: Fremde Seiten koennen ihn nicht ohne Erlaubnis mitschicken
        if self.request.headers.get("X-Freeciv") != "1":
            return self.send_error(403)
        if not (BASE / ".git").exists():
            return self.write({"ok": False, "text": "Hier nicht moeglich, das Paket stammt nicht aus Git."})
        try:
            proc = await asyncio.create_subprocess_exec(
                "git", "pull", "--ff-only", cwd=BASE, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out, _ = await asyncio.wait_for(proc.communicate(), 60)
        except (OSError, asyncio.TimeoutError) as err:
            log.warning("Aktualisieren fehlgeschlagen: %s", err)
            return self.write({"ok": False, "text": "Keine Antwort von GitHub."})
        text = out.decode("utf-8", "replace")
        log.info("Aktualisieren: %s", text.strip())
        self.write({"ok": proc.returncode == 0, "neu": "Already up to date" not in text})
        if source() != SOURCE:
            asyncio.get_running_loop().call_later(0.5, restart)


class Answer(Base):
    """Feste Antworten fuer Endpunkte des Originals, die hier keine Rolle spielen."""
    def initialize(self, text=""):
        self.text = text

    def post(self, *_):
        self.write(self.text)

    get = post


class Static(web.StaticFileHandler):
    def prepare(self):
        # App-Icon, Manifest und Hinweisseite holt das Handy ohne Anmeldung
        public = self.request.path.startswith("/app/") or self.request.path == "/sw.js"
        if PASSWORD and not public and not self.get_signed_cookie("fc", max_age_days=30):
            self.send_error(403)

    def set_extra_headers(self, path):
        cache = "max-age=86400" if path.endswith((".png", ".ogg", ".jpg", ".woff2", ".woff")) else "no-cache"
        self.set_header("Cache-Control", cache)

# ---------------------------------------------------------------- WebSocket

class Socket(websocket.WebSocketHandler):
    writer = None
    task = None
    port = None
    loading = None              # Name des Spielstands aus "/load"
    conn_id = player = None     # eigene Nummern im Spielserver
    turn = 0

    def prepare(self):
        if PASSWORD and not self.get_signed_cookie("fc", max_age_days=30):
            self.send_error(403)

    def check_origin(self, origin):
        """Nur die eigene Seite. Hinter einem Proxy steht der Name in X-Forwarded-Host."""
        host = urlparse(origin).netloc.lower()
        return host in (self.request.headers.get("Host", "").lower(),
                        self.request.headers.get("X-Forwarded-Host", "").lower())

    def get_compression_options(self):
        return {"compression_level": 6}

    def open(self, _):
        self.set_nodelay(True)

    async def refuse(self, text):
        await self.write_message(json.dumps([{"pid": 5, "message": text, "you_can_join": False, "conn_id": -1}]))

    async def on_message(self, message):
        if isinstance(message, bytes):
            return
        if self.writer is None:
            try:
                login = json.loads(message)
                name, port = str(login["username"]).lower(), int(login["port"])
            except (ValueError, KeyError, TypeError):
                return self.close()
            if not USER_RE.fullmatch(name) or port not in running():
                return await self.refuse("Name ungueltig oder Partie nicht mehr aktiv.")
            reader, self.writer = await asyncio.open_connection("127.0.0.1", port)
            self.port = port
            players[port] = players.get(port, 0) + 1
            self.dead = set()
            sockets.add(self)
            self.task = asyncio.create_task(self.pump(reader))
        if m := re.search(r'"/load ([\w.-]+)"', message):
            self.loading = m[1]
        data = message.encode()
        if len(data) + 3 > 65535:
            return
        self.writer.write(struct.pack(">H", len(data) + 3) + data + b"\0")

    def watch(self, text):
        """Mitlesen: neue Partie geladen? Eigenes Volk besiegt?"""
        pid = PID_RE.search(text)
        pid = int(pid[1]) if pid else 0
        if pid not in (5, 16, 51, 115, 127, 163):
            return
        try:
            p = json.loads(text)
        except ValueError:
            return
        if pid == 163:                      # PACKET_GAME_LOAD: bringt den Namen der alten Partie mit
            return name_saves(self.port, self.loading)
        if pid == 5:                        # PACKET_SERVER_JOIN_REPLY
            self.conn_id = p.get("conn_id")
        elif pid in (16, 127):              # PACKET_GAME_INFO, PACKET_NEW_YEAR
            self.turn = p.get("turn", self.turn)
            if self.turn > 0:
                start_chronicle(self.port)
        elif pid == 115:                    # PACKET_CONN_INFO
            if p.get("id") == self.conn_id:
                self.player = None if p.get("observer") else p.get("player_num")
        elif p.get("is_alive"):             # PACKET_PLAYER_INFO
            self.dead.discard(p.get("playerno"))
        else:
            self.dead.add(p.get("playerno"))
        if self.turn > 0 and self.player in self.dead and all(
                s.player is None or s.player in s.dead for s in sockets if s.port == self.port):
            finish_game(self.port, self.turn)

    async def pump(self, reader):
        """Pakete vom Spielserver lesen und gebuendelt an den Browser geben."""
        try:
            buf = b""
            while chunk := await reader.read(262144):
                buf += chunk
                out, pos = [], 0
                while len(buf) - pos >= 2:
                    size = struct.unpack_from(">H", buf, pos)[0]
                    if size < 3:
                        raise ValueError("ungueltige Paketgroesse")
                    if len(buf) - pos < size:
                        break
                    out.append(buf[pos + 2:pos + size - 1].decode("utf-8", "ignore"))
                    self.watch(out[-1])
                    pos += size
                buf = buf[pos:]
                if out:
                    await self.write_message("[" + ",".join(out) + "]")
        except (websocket.WebSocketClosedError, OSError, ValueError) as err:
            log.info("Verbindung beendet: %s", err)
        finally:
            self.close()

    def on_close(self):
        sockets.discard(self)
        if self.port is not None:
            players[self.port] = max(0, players.get(self.port, 1) - 1)
        if self.writer:
            self.writer.close()
        if self.task:
            self.task.cancel()


def source():
    return Path(__file__).read_bytes() + Path(chronik.__file__).read_bytes()


SOURCE = source()


def restart():
    """Neuen Servercode laden. Laufende Partien enden, der Autosave bleibt."""
    log.info("Neustart mit neuer Fassung")
    for c in chronicles.values():
        keep_chronicle(c)
    for proc in games.values():
        proc.terminate()
    os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])


def app():
    secret = hashlib.sha256((PASSWORD or SESSION).encode() + b"freeciv-mobil").hexdigest()
    return web.Application([
        (r"/", Home), (r"/login", Login), (r"/webclient/", Client),
        (r"/(?:css/)?bundle\.(js|css)", Bundle),
        (r"/civclientlauncher", Launcher), (r"/alive/(\d+)", Alive),
        (r"/statistik/([\w-]+)", Statistics), (r"/ruhmeshalle", HallOfFame),
        (r"/listsavegames", SaveList), (r"/aktualisieren", Update),
        (r"/validate_user", Answer, {"text": "user_does_not_exist"}),
        (r"/freeciv_time_played_stats", Answer), (r"/hall_of_fame_post", Answer),
        (r"/civsocket/(\d+)/status", Answer),
        (r"/civsocket/(\d+)", Socket),
        (r"/(.*)", Static, {"path": str(WEB)}),
    ], compress_response=True, cookie_secret=secret, websocket_ping_interval=25)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    SAVES.mkdir(parents=True, exist_ok=True)
    httpserver.HTTPServer(app(), xheaders=False).listen(PORT)
    log.info("Freeciv laeuft auf http://localhost:%s%s", PORT,
             "" if PASSWORD else "  (ohne Passwort, nur im Heimnetz verwenden)")
    try:
        while True:
            await asyncio.sleep(30)
            running()
            for c in chronicles.values():
                keep_chronicle(c)
    finally:
        for c in chronicles.values():
            keep_chronicle(c)
        for proc in games.values():
            proc.terminate()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
