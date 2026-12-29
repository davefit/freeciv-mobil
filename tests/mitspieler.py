"""Spielt eine Nation ueber den echten Weg (server.py, WebSocket) bis zum Ende der Partie.

Die Strategie waehlt alle paar Runden ein lokales Modell ueber Ollama, die einzelnen
Zuege macht dieses Programm. Aufruf:  python tests/mitspieler.py [Ausgabeordner]
Umgebungsvariablen: ADRESSE, MODELL (leer = ohne Modell), RUNDEN, STUFE, VOLK, TAKT
"""
import asyncio, collections, heapq, json, os, sys, time, traceback, urllib.request
from pathlib import Path
import websockets
import learning

ADRESSE = os.environ.get("ADRESSE", "http://localhost:8080")
OLLAMA = os.environ.get("OLLAMA", "http://127.0.0.1:11434")
MODELL = os.environ.get("MODELL", "gemma3:4b")
RUNDEN = int(os.environ.get("RUNDEN", "400"))
STUFE = os.environ.get("STUFE", "normal")
VOLK = os.environ.get("VOLK", "German")
TAKT = int(os.environ.get("TAKT", "20"))            # Gemma alle TAKT Runden fragen
HAENGT_NACH = int(os.environ.get("HAENGT_NACH", "180"))
SEED = os.environ.get("SEED", "")                   # same map and luck for a fair comparison
PARAMS = {**learning.load()["best"], **json.loads(os.environ.get("PARAMS", "{}"))}
MAX_RATE = {"Despotism": 60, "Tribal": 60, "Monarchy": 70, "Communism": 80, "Republic": 80, "Democracy": 90}
GOVERNMENTS = ["Communism", "Republic", "Monarchy"]  # best first; democracy falls into anarchy too often
WONDERS = ["Temple of Artemis", "Pyramids", "Great Library", "Hanging Gardens", "Marco Polo's Embassy",
           "Michelangelo's Chapel", "Leonardo's Workshop", "Sun Tzu's War Academy", "Copernicus' Observatory",
           "Isaac Newton's College", "J.S. Bach's Cathedral", "Adam Smith's Trading Co.", "Darwin's Voyage",
           "Hoover Dam", "A.Smith's Trading Co.", "King Richard's Crusade", "Statue of Zeus", "Colossus"]
AUS = Path(sys.argv[1] if len(sys.argv) > 1 else "partie").resolve()

EINHEIT, GEBAEUDE = 61, 20                          # VUT_UTYPE, VUT_IMPROVEMENT
RICHTUNG = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
FOKUS = {
    "expansion":    dict(ziel=14, wachen=1, rate=(40, 0, 60)),
    "wissenschaft": dict(ziel=9, wachen=1, rate=(30, 10, 60)),
    "wirtschaft":   dict(ziel=10, wachen=1, rate=(60, 0, 40)),
    "verteidigung": dict(ziel=8, wachen=2, rate=(50, 0, 50)),
}
BAUTEN = {
    "expansion": ["Warehouse", "Granary", "Temple", "Library", "Marketplace"],
    "wissenschaft": ["Library", "Temple", "University", "Marketplace", "Colosseum", "Bank"],
    "wirtschaft": ["Marketplace", "Library", "Temple", "Harbor", "Harbour", "Bank", "Colosseum"],
    "verteidigung": ["Barracks", "City Walls", "Temple", "Library", "Marketplace"],
}
VERTEIDIGER = ("Warriors", "Phalanx", "Pikemen", "Musketeers", "Alpine Troops", "Riflemen", "Mech. Inf.")
DANACH = ["Temple", "Library", "Marketplace", "City Walls", "Aqueduct", "Aqueduct, Lake", "Aqueduct, River",
          "Harbor", "Harbour", "Colosseum", "University", "Bank", "Sewer System", "Factory", "Courthouse",
          "Cathedral", "Stock Exchange", "Supermarket", "Research Lab", "Power Plant", "Hydro Plant"]
FORSCHUNG = ["Bronze Working", "Alphabet", "Ceremonial Burial", "The Republic", "Currency", "Trade", "Philosophy", "Construction",
             "Monarchy", "Sanitation", "Invention", "Theory of Gravity", "Railroad", "Electricity", "Industrialization",
             "Communism", "Conscription", "The Corporation", "Refrigeration", "Electronics", "Computers", "Space Flight",
             "Plastics", "Superconductors", "Fusion Power"]


def bit(roh, nr):
    return bool(roh) and nr // 8 < len(roh) and bool(roh[nr // 8] & (1 << (nr % 8)))


class Partie:
    builder = os.environ.get("BUILDER") != "0"      # dense cities, road network and caravans

    def __init__(self):
        self.extras = {}
        self.no_site = -99                          # last turn in which a settler found no place for a city
        self.most_cities, self.grown = 0, 0         # largest number of cities so far and the turn it was reached
        self.road_crew = set()                      # workers that connect the cities instead of working on their own
        self.road_plan = []
        self.caravans = {}                          # caravan -> (home city, target city)
        self.ws = None
        self.ich = None
        self.conn = None
        self.runde = 0
        self.zuletzt = 0.0
        self.gespielt = 0
        self.xsize = self.ysize = 0
        self.felder, self.einheiten, self.staedte, self.spieler = {}, {}, {}, {}
        self.utypen, self.bauten, self.techs, self.voelker, self.gelaende, self.regierung = {}, {}, {}, {}, {}, {}
        self.forschung = {}
        self.treaties = 0                           # concluded, as reported by the server
        self.wege = {}
        self.bau = {}                               # Stadt -> (Art, Nummer, Schilde)
        self.schlecht = collections.Counter()       # (Siedler, Ziel) ohne Erfolg
        self.los = asyncio.Event()
        self.ende = asyncio.Event()
        self.over = asyncio.Event()                 # the server reported the end of the whole game
        self.endstand = []
        self.fokus, self.grund = "expansion", "Start"
        self.luxus, self.gold_alt, self.steuer = 0, 50, PARAMS["tax_start"]
        self.beziehung = {}                         # Spieler -> DS_*
        self.vertrag = collections.defaultdict(list)
        self.zaehler = collections.Counter()
        self.meldungen = collections.deque(maxlen=400)
        self.log = open(AUS / "mitspieler.log", "w", encoding="utf-8")

    def sag(self, *t):
        zeile = f"[{self.runde:>3}] " + " ".join(str(x) for x in t)
        print(zeile, flush=True)
        self.log.write(zeile + "\n")
        self.log.flush()

    async def send(self, pid, **k):
        await self.ws.send(json.dumps({"pid": pid, **k}))

    async def chat(self, text):
        await self.send(26, message=text)

    # ------------------------------------------------------------ Empfang
    async def lesen(self):
        try:
            async for text in self.ws:
                for p in json.loads(text):
                    try:
                        await self.paket(p)
                    except Exception:
                        self.zaehler["Fehler im Mitspieler"] += 1
                        self.sag("FEHLER bei Paket", p.get("pid"), traceback.format_exc(limit=2))
        except websockets.ConnectionClosed as e:
            self.sag("Verbindung geschlossen:", e)
        finally:
            self.ende.set()
            self.los.set()

    async def paket(self, p):
        n = p.get("pid")
        self.zuletzt = time.time()
        self.zaehler[n] += 1
        if n == 5:
            if not p["you_can_join"]:
                raise RuntimeError(p["message"])
            self.conn = p["conn_id"]
            await self.send(119, gui=GUI_WEB, emerg_version=0, distribution="")
        elif n == 88:
            await self.send(89)
        elif n == 115 and p.get("id") == self.conn:
            if p.get("player_num", 1000) < 512:
                self.ich = p["player_num"]
        elif n == 17:
            self.xsize, self.ysize = p["xsize"], p["ysize"]
        elif n == 15:
            self.felder.setdefault(p["tile"], {}).update(p)
        elif n == 16:
            self.runde = p["turn"]
        elif n == 127:
            self.runde = p["turn"]
        elif n in (126, 128):
            self.los.set()
        elif n == 51:
            self.spieler.setdefault(p["playerno"], {}).update(p)
            if p["playerno"] == self.ich and p.get("is_alive") is False and self.runde > 1:
                self.sag("NIEDERLAGE: Die eigene Nation wurde ausgeloescht")
                self.zaehler["Niederlage"] += 1
                self.ende.set()
                self.los.set()
        elif n == 59:
            if self.ich in (p["plr1"], p["plr2"]):
                self.beziehung[p["plr2"] if p["plr1"] == self.ich else p["plr1"]] = p["type"]
        elif n == 50:
            self.spieler.pop(p["playerno"], None)
        elif n == 60:
            self.forschung.setdefault(p["id"], {}).update(p)
        elif n in (63, 64):
            self.einheiten.setdefault(p["id"], {}).update(p)
        elif n == 62:
            self.einheiten.pop(p["unit_id"], None)
        elif n in (31, 32, 256):
            self.staedte.setdefault(p["id"], {}).update(p)
        elif n == 30:
            self.staedte.pop(p["city_id"], None)
        elif n == 140:
            self.utypen[p["id"]] = p
        elif n == 150:
            self.bauten[p["id"]] = p
        elif n == 144:
            self.techs[p["id"]] = p
        elif n == 148:
            self.voelker[p["id"]] = p
        elif n == EXTRA_PACKET:
            self.extras[p.get("rule_name") or p.get("name")] = p["id"]
        elif n == 151:
            self.gelaende[p["id"]] = p
        elif n == 145:
            self.regierung[p["id"]] = p
        elif n == 288:
            f = self.wege.pop(p["unit_id"], None)
            if f and not f.done():
                f.set_result(p)
        elif n in (25, 28, 27):
            self.meldungen.append((self.runde, p.get("message", "")))
            self.treaties += "was agreed upon" in p.get("message", "")
            self.log.write(f"[{self.runde:>3}] > {p.get('message', '')}\n")
        elif n == 96:
            self.vertrag[p["counterpart"]] = []
        elif n == 100:
            self.vertrag[p["counterpart"]].append(p["type"])
        elif n == 104 and p.get("other_accepted") and not p.get("I_accepted"):
            # Nur annehmen, was nichts kostet: Waffenstillstand, Frieden, Botschaft
            arten = self.vertrag[p["counterpart"]]
            if arten and all(a in HARMLOS for a in arten):
                await self.send(103, counterpart=p["counterpart"])
                self.zaehler["Vertraege angenommen"] += 1
            else:
                await self.send(97, counterpart=p["counterpart"])
        elif n == 12:
            self.sag("SPIELENDE gemeldet")
            self.over.set()
            self.ende.set()
            self.los.set()
        elif n == 223:
            self.endstand.append(p)

    # ------------------------------------------------------------ Hilfen
    def xy(self, t):
        return t % self.xsize, t // self.xsize

    def feld(self, x, y):
        return y * self.xsize + x % self.xsize if 0 <= y < self.ysize else None

    def abstand(self, a, b):
        (ax, ay), (bx, by) = self.xy(a), self.xy(b)
        dx = abs(ax - bx)
        return max(min(dx, self.xsize - dx), abs(ay - by))

    def art(self, t):
        g = self.gelaende.get(self.felder.get(t, {}).get("terrain"))
        return (g.get("rule_name") or g.get("name")) if g else None

    def meine(self, was):
        return [x for x in list(was.values()) if x.get("owner") == self.ich]

    def name(self, tabelle, nr):
        x = tabelle.get(nr, {})
        return x.get("rule_name") or x.get("name", "?")

    def ist(self, e, *namen):
        return self.name(self.utypen, e.get("type")) in namen

    def technik(self):
        inv = self.forschung.get(self.ich, {}).get("inventions", [])
        return {self.name(self.techs, i): int(inv[i]) for i in self.techs if i < len(inv)}

    async def gehe(self, e, ziel):
        f = asyncio.get_running_loop().create_future()
        self.wege[e["id"]] = f
        await self.send(287, unit_id=e["id"], goal=ziel)
        try:
            weg = await asyncio.wait_for(f, 0.5)
        except asyncio.TimeoutError:
            self.wege.pop(e["id"], None)
            return False
        if not weg.get("length"):
            return False
        befehle = [{"order": 2 if d == -1 else 0 if i + 1 < weg["length"] else 3, "activity": 16, "target": 0,
                    "sub_target": 0, "action": ACTION_COUNT, "dir": d}
                   for i, d in enumerate(weg["dir"][:weg["length"]])]
        await self.send(73, unit_id=e["id"], src_tile=e["tile"], length=len(befehle), repeat=False,
                        vigilant=False, orders=befehle, dest_tile=ziel)
        return True

    # ------------------------------------------------------------ Zuege
    def bauplatz(self, t):
        art = self.art(t)
        if art in (None, "Ocean", "Deep Ocean", "Lake", "Glacier", "Mountains", "Inaccessible"):
            return -1
        if any(self.abstand(t, s["tile"]) < PARAMS["city_distance"] for s in self.staedte.values() if "tile" in s):
            return -1
        besitzer = self.felder[t].get("owner")
        if besitzer is not None and besitzer < 255 and besitzer != self.ich:
            return -1
        x, y = self.xy(t)
        punkte = 0
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                n = self.feld(x + dx, y + dy)
                punkte += {"Grassland": 3, "Plains": 3, "Hills": 2, "Ocean": 2, "Lake": 3, "Forest": 2,
                           "Desert": 1, "Swamp": 1, "Jungle": 1}.get(self.art(n) if n is not None else None, 0)
        return punkte

    def closeness(self, t):
        """Prefer sites next to the own cities: short roads, easy to defend, no gaps for rivals."""
        if not self.builder:
            return 0
        near = min((self.abstand(t, s["tile"]) for s in self.meine(self.staedte)), default=0)
        return 6 if 0 < near <= 4 else 3 if near == 5 else -3 * max(0, near - 6)

    def land(self, t):
        return self.art(t) not in (None, "Ocean", "Deep Ocean", "Lake", "Inaccessible")

    def has_road(self, t):
        return any(bit(self.felder.get(t, {}).get("extras"), self.extras[n]) for n in ("Road", "Railroad") if n in self.extras)

    def connection(self, a, b):
        """Cheapest land route between two cities; existing roads are almost free. Returns the tiles without a road."""
        cost, before, heap = {a: 0}, {}, [(0, a)]
        while heap:
            c, t = heapq.heappop(heap)
            if t == b:
                way = []
                while t != a:
                    way.append(t)
                    t = before[t]
                return [t for t in way if t != b and not self.has_road(t)]
            if c > cost[t] or c > 14:
                continue
            x, y = self.xy(t)
            for dx, dy in RICHTUNG:
                n = self.feld(x + dx, y + dy)
                if n is None or not self.land(n) or self.felder[n].get("owner") not in (None, 255, self.ich):
                    continue
                k = c + (0.1 if self.has_road(n) else 2 if self.art(n) in ("Mountains", "Jungle", "Swamp") else 1)
                if k < cost.get(n, 99):
                    cost[n], before[n] = k, t
                    heapq.heappush(heap, (k, n))
        return []

    def plan_roads(self):
        """Join all own cities to one network, always taking the closest city next."""
        cities = sorted((s["tile"] for s in self.meine(self.staedte)))
        plan, joined = [], cities[:1]
        rest = set(cities[1:])
        while rest and "Road" in self.extras:
            a, b = min(((a, b) for a in joined for b in rest), key=lambda k: (self.abstand(*k), k))
            rest.remove(b)
            joined.append(b)
            if self.abstand(a, b) <= 8:
                plan += self.connection(a, b)
        self.road_plan = list(dict.fromkeys(plan))

    async def build_road(self, e):
        """One worker of the road crew. False if there is nothing to do for it."""
        if e.get("activity") == 13:
            return True
        taken = {o.get("road") for o in self.meine(self.einheiten) if o["id"] != e["id"]}
        open_tiles = [t for t in self.road_plan if t not in taken and self.schlecht["road", t] < 4 and not self.has_road(t)]
        tile = min(open_tiles, key=lambda t: self.abstand(t, e["tile"]), default=None)
        if tile is None or self.bedroht(tile):
            e.pop("road", None)
            return False
        e["road"] = tile
        if e.get("ssa_controller", 0):
            await self.send(74, unit_id=e["id"], agent=0)
        if tile == e["tile"]:
            self.schlecht["road", tile] += 1
            self.zaehler["Roads ordered"] += 1
            await self.send(222, unit_id=e["id"], activity=13, target=self.extras["Road"])
        elif not await self.gehe(e, tile):
            self.schlecht["road", tile] += 2
        return True

    def way(self, a, b):
        (ax, ay), (bx, by) = self.xy(a), self.xy(b)
        dx = abs(ax - bx)
        return min(dx, self.xsize - dx) + abs(ay - by)

    def trade_target(self, home):
        """Best city for a trade route: far away, foreign ones count twice. Two routes per own city."""
        used = collections.Counter(c for pair in self.caravans.values() for c in pair)
        if used[home["id"]] >= 2:
            return None
        best, target = 0, None
        for s in list(self.staedte.values()):
            if "tile" not in s or s["id"] == home["id"] or used[s["id"]] >= 2 or (home["id"], s["id"]) in self.caravans.values():
                continue
            own, way = s.get("owner") == self.ich, self.way(home["tile"], s["tile"])
            if not 9 <= way <= 30 or self.schlecht["trade", home["id"], s["id"]] > 2:
                continue
            if not own and self.beziehung.get(s.get("owner")) not in (DS["PEACE"], DS["ALLIANCE"]):
                continue
            value = (way + 3 * s.get("size", 1)) * (1 if own else 2)
            if value > best:
                best, target = value, s
        return target

    async def caravan(self, e):
        home = self.staedte.get(e.get("homecity"))
        if not home:
            return
        target = self.staedte.get(self.caravans.get(e["id"], (0, 0))[1])
        if not target:
            self.caravans.pop(e["id"], None)
            target = self.trade_target(home)
            if not target:
                return
            self.caravans[e["id"]] = (home["id"], target["id"])
        if self.abstand(e["tile"], target["tile"]) <= 1:
            tries = self.schlecht["enter", e["id"]] = self.schlecht["enter", e["id"]] + 1
            self.zaehler["Caravans arrived"] += tries == 1
            # First a lasting route, otherwise at least the one-time revenue
            await self.send(84, action_type=20 if tries < 3 else 21, actor_id=e["id"], target_id=target["id"], sub_tgt_id=0, name="")
        elif not await self.gehe(e, target["tile"]):
            key = "trade", home["id"], target["id"]
            self.schlecht[key] += 1
            if self.schlecht[key] > 2:
                self.caravans.pop(e["id"])

    async def siedler(self, e):
        hier = self.bauplatz(e["tile"])
        beste, ziel = hier + 4 + (self.closeness(e["tile"]) if hier > 0 else 0), e["tile"] if hier > 0 else None
        x, y = self.xy(e["tile"])
        weite = 3 if self.runde < 5 else 9
        belegt = {o.get("ziel") for o in self.meine(self.einheiten) if o["id"] != e["id"]}
        for dx in range(-weite, weite + 1):
            for dy in range(-weite, weite + 1):
                t = self.feld(x + dx, y + dy)
                if t is None or t in belegt or self.schlecht[e["id"], t] > 1:
                    continue
                p = self.bauplatz(t)
                p += self.closeness(t) if p > 0 else 0
                if p > 0 and p - 2 * max(abs(dx), abs(dy)) > beste:
                    beste, ziel = p - 2 * max(abs(dx), abs(dy)), t
        if e.get("ziel") and self.bauplatz(e["ziel"]) > 0 and self.schlecht[e["id"], e["ziel"]] < 2:
            ziel = e["ziel"]
        if ziel is None:
            self.no_site = self.runde
            stadt = min((s for s in self.meine(self.staedte)), default=None,
                        key=lambda s: self.abstand(s["tile"], e["tile"]))
            if stadt and stadt["tile"] == e["tile"]:
                await self.send(84, action_type=28, actor_id=e["id"], target_id=stadt["id"], sub_tgt_id=0, name="")
            elif stadt:
                await self.gehe(e, stadt["tile"])
            return
        e["ziel"] = ziel
        if ziel == e["tile"]:
            self.schlecht[e["id"], ziel] += 1
            await self.send(84, action_type=27, actor_id=e["id"], target_id=ziel, sub_tgt_id=0,
                            name=f"Stadt{len(self.meine(self.staedte)) + 1}-{self.runde}")
        elif not await self.gehe(e, ziel):
            self.schlecht[e["id"], ziel] += 2

    async def ziehen(self):
        staedte = self.meine(self.staedte)
        wachen = collections.Counter()
        if self.builder:
            workers = sorted(e["id"] for e in self.meine(self.einheiten) if self.ist(e, "Workers", "Engineers"))
            self.road_crew = set(workers[1::3])
            if self.runde % 3 == 0:
                self.plan_roads()
        for e in self.meine(self.einheiten):
            typ = self.utypen.get(e.get("type"), {})
            if not typ or not e.get("movesleft"):
                if typ.get("defense_strength"):
                    wachen[e["tile"]] += 1
                continue
            if self.ist(e, "Settlers", "Migrants"):
                await self.siedler(e)
            elif self.ist(e, "Leader"):
                # Stirbt der Leader, ist die Partie verloren: in die sicherste Stadt und dort bleiben
                heim = [s for s in staedte if s["tile"] == e["tile"]]
                if staedte and (not heim or self.bedroht(e["tile"]) > 3):
                    besetzt = collections.Counter(o["tile"] for o in self.meine(self.einheiten)
                                                  if self.utypen.get(o.get("type"), {}).get("defense_strength", 0) > 0)
                    ziel = max(staedte, key=lambda s: 2 * besetzt[s["tile"]] - 3 * self.bedroht(s["tile"])
                               - self.abstand(s["tile"], e["tile"]))
                    if ziel["tile"] != e["tile"]:
                        await self.gehe(e, ziel["tile"])
                elif heim and e.get("activity") not in (4, 10):
                    await self.send(222, unit_id=e["id"], activity=10, target=-1)
            elif self.builder and self.ist(e, "Caravan", "Freight"):
                await self.caravan(e)
            elif self.ist(e, "Workers", "Engineers"):
                if e["id"] in self.road_crew and await self.build_road(e):
                    continue
                if e.get("ssa_controller", 0) != 1:
                    await self.send(74, unit_id=e["id"], agent=1)
            elif self.ist(e, "Explorer") or (self.runde < 40 and self.ist(e, "Horsemen")):
                if e.get("ssa_controller", 0) != 2 and self.schlecht[e["id"], "x"] < 5:
                    self.schlecht[e["id"], "x"] += 1
                    await self.send(74, unit_id=e["id"], agent=2)
            elif typ.get("defense_strength", 0) > 0 and staedte:
                in_stadt = any(s["tile"] == e["tile"] for s in staedte)
                if in_stadt and wachen[e["tile"]] < self.soll_wachen(e["tile"]):
                    wachen[e["tile"]] += 1
                    if e.get("activity") not in (4, 10):
                        await self.send(222, unit_id=e["id"], activity=10, target=-1)
                else:
                    ohne = [s for s in staedte if wachen[s["tile"]] < self.soll_wachen(s["tile"]) and s["tile"] != e["tile"]]
                    ziel = min(ohne, key=lambda s: self.abstand(s["tile"], e["tile"]), default=None)
                    if ziel and self.schlecht[e["id"], ziel["tile"]] < 3:
                        self.schlecht[e["id"], ziel["tile"]] += 1
                        await self.gehe(e, ziel["tile"])
                    elif e.get("activity") not in (4, 10):
                        await self.send(222, unit_id=e["id"], activity=10, target=-1)

    def fuehrer(self):
        return next((e for e in self.meine(self.einheiten) if self.ist(e, "Leader")), None)

    def raiders_near(self, tile):
        """Barbarians that can reach the tile within a few turns."""
        return self.builder and any(
            "tile" in e and self.name(self.voelker, self.spieler.get(e.get("owner"), {}).get("nation")) in ("Barbarian", "Pirate")
            and self.abstand(e["tile"], tile) <= 9 for e in list(self.einheiten.values()))

    def bedroht(self, tile):
        """Feindliche Einheiten (Krieg oder Barbaren) in der Naehe eines Feldes."""
        n = 0
        for e in list(self.einheiten.values()):
            o = e.get("owner")
            if o == self.ich or "tile" not in e or self.abstand(e["tile"], tile) > 4:
                continue
            volk = self.name(self.voelker, self.spieler.get(o, {}).get("nation"))
            if self.utypen.get(e.get("type"), {}).get("attack_strength") and volk != "Animal Kingdom" and (
                    self.beziehung.get(o) == DS["WAR"] or volk in ("Barbarian", "Pirate")):
                n += 1
        return n

    def soll_wachen(self, tile):
        chef = self.fuehrer()
        return (PARAMS["guards"] + (self.runde > PARAMS["second_guard_turn"]) + (self.runde > PARAMS["third_guard_turn"])
                + max(min(2, self.bedroht(tile)), 2 * self.raiders_near(tile)) + (3 if chef and chef["tile"] == tile and self.runde > 25 else 0))

    def unruhe(self, s):
        letzte = lambda k: (s.get(k) or [0])[-1]
        return letzte("ppl_unhappy") + 2 * letzte("ppl_angry") > letzte("ppl_happy")

    async def verhandeln(self):
        """Allen Nationen im Krieg Waffenstillstand anbieten, danach Frieden."""
        if self.runde % 6:
            return
        for nr, stand in list(self.beziehung.items()):
            if stand not in (DS["WAR"], DS["CEASEFIRE"]) or not self.spieler.get(nr, {}).get("is_alive"):
                continue
            art = CLAUSE["CEASEFIRE"] if stand == DS["WAR"] else CLAUSE["PEACE"]
            for k in (CLAUSE["EMBASSY"], art):
                await self.send(95, counterpart=nr)
                for geber in ((self.ich, nr) if k == CLAUSE["EMBASSY"] else (self.ich,)):
                    await self.send(99, counterpart=nr, giver=geber, type=k, value=0)
                await self.send(103, counterpart=nr)
                await asyncio.sleep(0.08)
                await self.send(97, counterpart=nr)

    def trade_partner(self, nr):
        """Nations we are willing to strengthen with our knowledge."""
        return self.beziehung.get(nr) not in (None, DS["WAR"], DS["NO_CONTACT"])

    async def offer(self, nr, *clauses):
        """Propose one treaty; True when the other side agreed. Clauses: (giver, type, value)."""
        before = self.treaties
        await self.send(95, counterpart=nr)
        for giver, kind, value in clauses:
            await self.send(99, counterpart=nr, giver=giver, type=kind, value=value)
        await self.send(103, counterpart=nr)
        for _ in range(60):                         # the confirmation takes a moment, longer on a busy server
            await asyncio.sleep(0.02)
            if self.treaties > before:
                return True
        await self.send(97, counterpart=nr)
        return self.treaties > before

    async def trade(self):
        """Swap technology with everybody who is not an enemy. Embassies show what the others know."""
        if self.runde % 4 or os.environ.get("TRADE") == "0":
            return
        me, adv = self.ich, CLAUSE["ADVANCE"]
        value = lambda i: self.techs[i].get("num_reqs", 0)
        for nr in list(self.beziehung):
            if not self.trade_partner(nr) or not self.spieler.get(nr, {}).get("is_alive"):
                continue
            for _ in range(4):
                mine, theirs = (self.forschung.get(k, {}).get("inventions", []) for k in (me, nr))
                state = lambda inv, i: int(inv[i]) if i < len(inv) else 0       # 2 known, 1 could learn it now
                if not any(state(theirs, i) == 2 for i in self.techs if value(i) > 0):
                    # Nobody gives an embassy for free, but at peace one of our technologies pays for it
                    known = sorted((i for i in self.techs if state(mine, i) == 2 and value(i) > 0), key=value)
                    if self.beziehung[nr] not in (DS["PEACE"], DS["ALLIANCE"]):
                        break
                    for gift in known[::-1][:4]:
                        if await self.offer(nr, (nr, CLAUSE["EMBASSY"], 0), (me, adv, gift)):
                            self.zaehler["Embassies bought"] += 1
                            break
                    await asyncio.sleep(0.05)
                    break
                want = sorted((i for i in self.techs if state(theirs, i) == 2 and state(mine, i) == 1), key=value)
                give = sorted((i for i in self.techs if state(mine, i) == 2 and state(theirs, i) == 1), key=value)
                if not want or not give:
                    break
                deals = [[(nr, adv, want[0]), (me, adv, give[-1])]]
                if len(give) > 1:
                    deals.append(deals[0] + [(me, adv, give[-2])])
                for deal in deals:
                    if await self.offer(nr, *deal):
                        self.zaehler["Technologies swapped"] += 1
                        break
                else:
                    break
                await asyncio.sleep(0.05)

    def best_city(self):
        """The own city with the highest production."""
        own = [s for s in self.meine(self.staedte) if s.get("surplus")]
        return max(own, key=lambda s: (s["surplus"][1], -s["id"]))["id"] if own else None

    def waehle_bau(self, s, wachen, siedler, arbeiter):
        kann_e = {self.name(self.utypen, i): i for i in self.utypen if bit(s.get("can_build_unit"), i)}
        kann_g = {self.name(self.bauten, i): i for i in self.bauten if bit(s.get("can_build_improvement"), i)}
        hat = {self.name(self.bauten, i) for i in self.bauten if bit(s.get("improvements"), i)}
        staedte = len(self.meine(self.staedte))
        krieger = [i for n, i in kann_e.items() if n in VERTEIDIGER]
        if wachen < self.soll_wachen(s["tile"]) and krieger:
            return EINHEIT, max(krieger, key=lambda i: self.utypen[i].get("defense_strength", 0))
        # Also in cities of size 1: they collect production while they grow
        at_once = PARAMS["settlers_at_once"]
        if self.builder:                            # the bigger the empire, the more settlers, until the land is full
            if staedte > self.most_cities:
                self.most_cities, self.grown = staedte, self.runde
            stuck = self.runde - self.no_site < 25 or siedler > 1 and self.runde - self.grown > 12
            at_once = 0 if stuck else max(at_once, staedte // 3)
            # Settlers must not crowd out the workers, otherwise the land stays bare
            crew = next((n for n in ("Engineers", "Workers") if n in kann_e), None)
            if crew and staedte >= 4 and arbeiter < staedte * PARAMS["workers_per_city"] / 2:
                return EINHEIT, kann_e[crew]
        # Raiders wipe out a city of size 1 instead of capturing it, so do not shrink cities that far once they roam
        too_small = self.builder and self.runde > 55 and s.get("size", 1) < 3
        if "Settlers" in kann_e and staedte + siedler < PARAMS["city_target"] and siedler < at_once and not too_small:
            return EINHEIT, kann_e["Settlers"]
        for n in ("Engineers", "Workers"):
            if n in kann_e and arbeiter < max(1, staedte * PARAMS["workers_per_city"]):
                return EINHEIT, kann_e[n]
        ruhe = ["Temple", "Marketplace", "Colosseum", "Michelangelo's Chapel", "Cathedral"] if self.unruhe(s) else []
        ich = self.spieler.get(self.ich, {})
        arm = ich.get("gold", 0) < PARAMS["poor_below"] and ich.get("expected_income", 0) < 0
        # Grow first: without an aqueduct the city stops at size 8, without a sewer at 16
        size = s.get("size", 1)
        grow = [n for n in DANACH if n.startswith("Aqueduct")] if 7 <= size < 9 else ["Sewer System"] if size >= 15 else []
        if not arm and self.runde >= PARAMS["wonders_from"] and s["id"] == self.best_city() and not grow:
            wonder = next((n for n in WONDERS if n in kann_g), None)
            if wonder and "Library" in hat:
                return GEBAEUDE, kann_g[wonder]
        chef = self.fuehrer()
        schutz = ["City Walls"] if self.bedroht(s["tile"]) > 1 or chef and chef["tile"] == s["tile"] else []
        if arm and not ruhe:                        # Unterhalt sparen, lieber Geld machen
            return (GEBAEUDE, kann_g["Coinage"]) if "Coinage" in kann_g else None
        if self.builder and not ruhe and not grow and "Library" in hat and (s.get("surplus") or [0, 0])[1] >= 4:
            cart = next((n for n in ("Freight", "Caravan") if n in kann_e), None)
            if cart and self.trade_target(s):
                return EINHEIT, kann_e[cart]
        # Buildings cost gold every turn, a tiny city does not earn that back
        small = {"Temple": 4, "Library": 3, "Marketplace": 5, "Barracks": 99, "City Walls": 3}
        early = {n for n, need in small.items() if size < need and n not in ruhe + schutz}
        for n in ruhe + grow + schutz + ["Temple", "Library", "Marketplace"] + BAUTEN[self.fokus] + DANACH:
            if n in kann_g and n not in hat and n not in early and (size >= 5 or n in small or n in ruhe + grow):
                return GEBAEUDE, kann_g[n]
        for n in ("Coinage",):
            if n in kann_g:
                return GEBAEUDE, kann_g[n]
        return None

    async def bauen(self):
        einheiten = self.meine(self.einheiten)
        siedler = sum(self.ist(e, "Settlers") for e in einheiten)
        arbeiter = sum(self.ist(e, "Workers", "Engineers") for e in einheiten)
        gold = self.spieler.get(self.ich, {}).get("gold", 0)
        for s in self.meine(self.staedte):
            jetzt = (s.get("production_kind"), s.get("production_value"))
            alt = self.bau.get(s["id"])
            beste = max((t.get("defense_strength", 0) for i, t in self.utypen.items()
                         if bit(s.get("can_build_unit"), i) and self.name(self.utypen, i) in VERTEIDIGER), default=1)
            wachen = sum(e["tile"] == s["tile"] and 2 * self.utypen.get(e["type"], {}).get("defense_strength", 0) >= beste
                         and not self.ist(e, "Workers", "Engineers", "Settlers", "Leader") for e in einheiten)
            muenzen = jetzt[0] == GEBAEUDE and self.name(self.bauten, jetzt[1]) == "Coinage"
            not_stand = wachen < self.soll_wachen(s["tile"]) and self.bedroht(s["tile"]) > 0
            if not_stand or alt is None or alt[:2] != jetzt or s.get("shield_stock", 0) < alt[2] or muenzen:
                wahl = self.waehle_bau(s, wachen, siedler, arbeiter)
                if wahl and wahl != jetzt:
                    await self.send(35, city_id=s["id"], production_kind=wahl[0], production_value=wahl[1])
                    jetzt = wahl
                if wahl and wahl[0] == EINHEIT:
                    siedler += self.name(self.utypen, wahl[1]) == "Settlers"
                    arbeiter += self.name(self.utypen, wahl[1]) in ("Workers", "Engineers")
            self.bau[s["id"]] = (*jetzt, s.get("shield_stock", 0))
            preis = s.get("buy_cost", 0)
            if not muenzen and 0 < preis <= gold - (5 if not_stand else PARAMS["gold_reserve"]) and s.get("shield_stock", 0) > 0 and not s.get("did_buy") and not (
                    jetzt[0] == EINHEIT and self.name(self.utypen, jetzt[1]) == "Settlers" and s.get("size", 1) < 2):
                await self.send(34, city_id=s["id"])
                self.bau[s["id"]] = (*jetzt, 1 << 30)
                gold -= preis

    async def verwalten(self):
        f, t = self.forschung.get(self.ich, {}), self.technik()
        nr = {self.name(self.techs, i): i for i in self.techs}
        ziel = next((n for n in FORSCHUNG if n in t and t[n] != 2 and nr[n] != f.get("researching")), None)
        if ziel and f.get("tech_goal") != nr[ziel]:
            await self.send(56, tech=nr[ziel])
        if self.name(self.techs, f.get("researching")) in ("?", "None") or self.runde == 1:
            offen = [n for n in FORSCHUNG if t.get(n) == 1] or [n for n, z in t.items() if z == 1]
            if offen:
                await self.send(55, tech=nr[offen[0]])
        ich = self.spieler.get(self.ich, {})
        needs = {"Republic": "The Republic"}
        form = next((g for g in GOVERNMENTS if t.get(needs.get(g, g)) == 2), None)
        now = self.name(self.regierung, ich.get("government"))
        gid = next((i for i in self.regierung if self.name(self.regierung, i) == form), None)
        if gid is not None and now not in (form, "Anarchy") and self.runde % 5 == 0:
            await self.send(54, government=gid)
        # Regler nachfuehren: Luxus gegen Aufstaende, Steuern gegen Geldnot
        staedte, gold = self.meine(self.staedte), ich.get("gold", 0)
        unruhig = sum(self.unruhe(s) for s in staedte)
        if self.runde % 3 == 0:
            self.luxus = min(40, self.luxus + 10) if unruhig > len(staedte) // 8 else max(0, self.luxus - 10)
            income = ich.get("expected_income", 0)
            if gold < PARAMS["gold_reserve"] and income < 3 or income < 0 and gold < -20 * income:
                self.steuer = min(80, self.steuer + 10)
            elif income > 3 and gold > PARAMS["gold_reserve"]:
                self.steuer = max(10, self.steuer - 10)
            self.gold_alt = gold
        grenze = MAX_RATE.get(now, 60)
        lux = min(self.luxus, grenze)
        steuer = min(max(self.steuer, 100 - grenze - lux), grenze, 100 - lux)
        rate = (steuer, lux, 100 - lux - steuer)
        if (ich.get("tax"), ich.get("luxury"), ich.get("science")) != rate:
            await self.send(53, tax=rate[0], luxury=rate[1], science=rate[2])

    async def fragen(self):
        if not MODELL:
            return
        ich = self.spieler.get(self.ich, {})
        andere = [f"{p.get('name')}: Punkte {p.get('score')}" for n, p in self.spieler.items()
                  if n != self.ich and p.get("is_alive", True)]
        text = (f"Du regierst eine Nation in Freeciv. Runde {self.runde} von {RUNDEN}. Du hast "
                f"{len(self.meine(self.staedte))} Staedte, {ich.get('gold')} Gold, {ich.get('score')} Punkte, "
                f"{sum(z == 2 for z in self.technik().values())} Technologien. Gegner: {'; '.join(andere[:6])}. "
                f"Letzte Meldungen: {' | '.join(m for _, m in list(self.meldungen)[-6:])[:500]}. "
                f"Bisherige Strategie: {self.fokus}. Waehle die beste Strategie fuer die naechsten {TAKT} Runden "
                "und begruende sie in einem kurzen Satz.")
        schema = {"type": "object", "required": ["fokus", "grund"], "properties": {
            "fokus": {"type": "string", "enum": list(FOKUS)}, "grund": {"type": "string"}}}
        koerper = json.dumps({"model": MODELL, "prompt": text, "stream": False, "format": schema,
                              "keep_alive": "30m", "options": {"num_predict": 160, "temperature": 0.4}}).encode()

        def ruf():
            r = urllib.request.Request(OLLAMA + "/api/generate", koerper, {"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(r, timeout=90).read())["response"]
        beginn = time.time()
        try:
            antwort = json.loads(await asyncio.to_thread(ruf))
            self.fokus = antwort["fokus"] if antwort.get("fokus") in FOKUS else self.fokus
            self.grund = str(antwort.get("grund", ""))[:160]
            self.zaehler["Gemma"] += 1
            self.sag(f"{MODELL} ({time.time() - beginn:.0f} s): {self.fokus} - {self.grund}")
        except Exception as e:
            self.zaehler["Gemma ohne gueltige Antwort"] += 1
            self.sag("Modell ohne gueltige Antwort:", repr(e)[:120])

    async def zug(self):
        # Erst ziehen, wenn der Server alle Einheiten der neuen Runde gemeldet hat
        while time.time() - self.zuletzt < 0.12 and not self.ende.is_set():
            await asyncio.sleep(0.03)
        if self.runde == 1 or self.runde % TAKT == 0:
            await self.fragen()
        for teil in (self.verwalten, self.verhandeln, self.trade, self.ziehen, self.bauen):
            try:
                await teil()
            except websockets.ConnectionClosed:
                raise
            except Exception:
                self.zaehler["Fehler im Mitspieler"] += 1
                self.sag("FEHLER", teil.__name__, traceback.format_exc(limit=3))
        if self.runde % 10 == 0 or self.runde <= 3:
            ich = self.spieler.get(self.ich, {})
            self.sag(f"Staedte {len(self.meine(self.staedte))}, Einheiten {len(self.meine(self.einheiten))}, "
                     f"Gold {ich.get('gold')}, Punkte {ich.get('score')}, "
                     f"Technologien {sum(z == 2 for z in self.technik().values())}, "
                     f"Unruhe {sum(self.unruhe(s) for s in self.meine(self.staedte))}, "
                     f"Krieg mit {sum(z == DS['WAR'] for z in self.beziehung.values())}, "
                     f"Regler {ich.get('tax')}/{ich.get('luxury')}/{ich.get('science')}")
        await self.send(52, turn=self.runde)

    def learn(self, port):
        """After a lost game: review the recorded statistics and write down the lessons.

        Fair play: the statistics show hidden information about the rivals. They are only read
        when the game is over, and only if it was lost. A win is noted without looking at them.
        """
        if not self.over.is_set():
            return self.sag("No review: the game is still running")
        scores = {p["player_id"]: p.get("score", 0) for p in self.endstand}
        others = [v for k, v in scores.items() if k != self.ich]
        # From the public final scores, so it is known after a win as well
        fitness = round(scores.get(self.ich, 0) * len(others) / max(1, sum(others)), 3) if others else 0
        if scores and scores.get(self.ich, 0) > max(others, default=0) and not self.zaehler["Niederlage"]:
            result = {"params": PARAMS, "seed": SEED, "won": True, "score": scores.get(self.ich, 0), "fitness": fitness, "lessons": []}
            (AUS / "result.json").write_text(json.dumps(result, indent=1), "utf-8")
            return self.sag("Won, no review needed")
        try:
            stats = json.loads(urllib.request.urlopen(f"{ADRESSE}/statistik/{port}", timeout=20).read())
            result = {"params": PARAMS, "seed": SEED, "won": False, "score": scores.get(self.ich, 0), "fitness": fitness, "review": learning.review(stats)}
            result["lessons"] = learning.lessons(result["review"], PARAMS)
            (AUS / "result.json").write_text(json.dumps(result, indent=1), "utf-8")
            self.sag("Review:", result["review"])
            self.sag("Lessons:", "; ".join(sorted({reason for reason, _, _ in result["lessons"]})) or "none")
        except Exception as e:
            self.sag("No review possible:", repr(e)[:200])

    # ------------------------------------------------------------ Ablauf
    async def spielen(self):
        beginn = time.time()
        r = urllib.request.Request(ADRESSE + "/civclientlauncher?action=new", b"", method="POST")
        with urllib.request.urlopen(r, timeout=30) as a:
            port = int(a.headers["port"])
        self.sag("Partie auf Port", port)
        async with websockets.connect(f"{ADRESSE.replace('http', 'ws', 1)}/civsocket/{port}",
                                      max_size=None, ping_interval=None) as self.ws:
            await self.send(4, username="civplayerone", capability="+Freeciv.Web.Devel-3.3", version_label="-dev",
                            major_version=3, minor_version=1, patch_version=90, port=port, password=None)
            leser = asyncio.create_task(self.lesen())
            for _ in range(100):
                if self.ich is not None and self.voelker:
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(1)
            seeds = (f"/set mapseed {SEED}", f"/set gameseed {SEED}") if SEED else ()
            for b in ("/set aifill 5", f"/set endturn {RUNDEN}", f"/{STUFE}", *seeds):
                await self.chat(b)
            volk = next((n for n in self.voelker.values() if n.get("rule_name") == VOLK), None)
            if volk:
                await self.send(10, player_no=self.ich, nation_no=volk["id"], is_male=True, name="CivPlayerOne",
                                style=volk["style"])
            await asyncio.sleep(1)
            self.los.clear()
            await self.send(11, is_ready=True, player_no=self.ich)
            while not self.ende.is_set():
                try:
                    await asyncio.wait_for(self.los.wait(), HAENGT_NACH)
                except asyncio.TimeoutError:
                    self.sag(f"HAENGT: seit {HAENGT_NACH} s keine neue Runde")
                    break
                self.los.clear()
                if self.runde > self.gespielt and not self.ende.is_set():
                    self.gespielt = self.runde
                    try:
                        await self.zug()
                    except websockets.ConnectionClosed:
                        break
            if self.zaehler["Niederlage"] and not self.over.is_set():
                try:                                # the others play on without us, wait for the real end
                    await asyncio.wait_for(self.over.wait(), 1800)
                except asyncio.TimeoutError:
                    pass
            await asyncio.sleep(2)
            leser.cancel()
        fertig = bool(self.zaehler[12])
        self.learn(port)
        self.sag(f"{'PARTIE BEENDET' if fertig else 'NIEDERLAGE' if self.zaehler['Niederlage'] else 'ABGEBROCHEN'} in Runde {self.runde} nach {time.time() - beginn:.0f} s")
        for p in sorted(self.endstand, key=lambda p: -p.get("score", 0)):
            sp = self.spieler.get(p["player_id"], {})
            self.sag(f"  {sp.get('name')} ({self.name(self.voelker, sp.get('nation'))}): {p.get('score')} Punkte",
                     "SIEGER" if p.get("winner") else "")
        self.sag("Zaehler:", {k: v for k, v in self.zaehler.items() if isinstance(k, str)})
        self.sag("Letzte Meldungen:", *(f"\n   {r}: {m}" for r, m in list(self.meldungen)[-15:]))
        return fertig


EXTRA_PACKET = 232                                  # one kind of tile improvement: road, mine, ...
ACTION_COUNT = GUI_WEB = 0                          # liest konstanten() aus dem Client
HARMLOS = set()
DS, CLAUSE = {}, {}


def konstanten():
    """Nummern aus dem Client lesen, damit sie immer zum Server passen."""
    global ACTION_COUNT, GUI_WEB
    import re
    js = Path(__file__).resolve().parent.parent / "web" / "javascript"
    alles = "\n".join(f.read_text("utf-8", "replace") for f in js.glob("*.js"))
    werte = {k: int(v) for k, v in re.findall(r"^var (\w+) *= *(-?\d+);", alles, re.M)}
    ACTION_COUNT, GUI_WEB = werte["ACTION_COUNT"], werte["GUI_WEB"]
    DS.update((k[3:], v) for k, v in werte.items() if k.startswith("DS_"))
    CLAUSE.update((k[7:], v) for k, v in werte.items() if k.startswith("CLAUSE_"))
    HARMLOS.update(werte[k] for k in ("CLAUSE_CEASEFIRE", "CLAUSE_PEACE", "CLAUSE_EMBASSY") if k in werte)


if __name__ == "__main__":
    AUS.mkdir(parents=True, exist_ok=True)
    konstanten()
    sys.exit(0 if asyncio.run(Partie().spielen()) else 1)
