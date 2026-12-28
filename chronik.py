"""Chronik und Statistik je Partie.

config/chronik.lua schreibt Zeilen "@C|..." ins Protokoll des Spielservers. Hier werden sie
gelesen und als <Partie>.json.gz abgelegt, damit Statistik und Ruhmeshalle erhalten bleiben.
"""
import gzip, json, logging, os, re
from urllib.parse import unquote

log = logging.getLogger("freeciv-mobil")
STUFEN = {"Novice": 1, "Easy": 2, "Normal": 3, "Hard": 4, "Cheating": 5}
WERTE = ["lebt", "punkte", "buerger", "staedte", "technik", "zukunft", "wunder", "gold", "einheiten",
         "kultur", "unruhig", "gebaut", "verloren", "angriffe"]
ZEILE = re.compile(r"@C\|(.*)")
STUFE = re.compile(r"(?:now has AI skill level '|: '/)(novice|easy|normal|hard|cheating)'", re.I)
STAND = re.compile(r"^(.+?)-T(\d+)-")
NAME = re.compile(r"[\w-]{1,80}")


class Chronik:
    def __init__(self, protokoll, ordner):
        self.protokoll, self.ordner = protokoll, ordner
        self.pos, self.rest, self.neu = 0, b"", False
        self.leer(None)

    def leer(self, name):
        self.d = {"name": name, "stufe": 1, "beendet": False, "werte": WERTE, "spieler": {},
                  "jahre": {}, "runden": {}, "ereignisse": [], "wunder": {}, "jetzt": {}, "karte": {}}

    def benenne(self, name, stand=None):
        """Neue Partie. Aus einem geladenen Spielstand die Vorgeschichte bis dahin uebernehmen."""
        self.lies()
        stufe = self.d["stufe"]
        self.leer(name)
        self.d["stufe"] = stufe
        m = STAND.match(stand or "")
        alt = lade(self.ordner, m[1]) if m else None
        if alt:
            runde = int(m[2])
            for k in ("jahre", "runden"):
                self.d[k] = {r: w for r, w in alt[k].items() if int(r) < runde}
            self.d["ereignisse"] = [e for e in alt["ereignisse"] if e[0] < runde]
            self.d["spieler"] = alt["spieler"]
            # Zaehler des Skripts beginnen neu, der alte Stand kommt dazu
            letzte = self.d["runden"].get(str(max(map(int, self.d["runden"]), default=0)), {})
            self.d["basis"] = {p: w[11:14] for p, w in letzte.items()}

    def lies(self):
        try:
            with open(self.protokoll, "rb") as f:
                f.seek(self.pos)
                roh = f.read()
        except OSError:
            return
        self.pos += len(roh)
        *zeilen, self.rest = (self.rest + roh).split(b"\n")
        for z in zeilen:
            z = z.decode("utf-8", "replace")
            try:
                if m := ZEILE.search(z):
                    self.zeile(m[1].strip().split("|"))
                elif m := STUFE.search(z):
                    self.d["stufe"] = STUFEN.get(m[1].capitalize(), self.d["stufe"])
                elif "Game saved as" in z and "-final.sav" in z:
                    self.d["beendet"] = self.neu = True
            except (ValueError, IndexError) as err:
                log.warning("Chronik: Zeile nicht lesbar (%r): %s", err, z[:200])

    def zeile(self, t):
        art, runde, t = t[0], int(t[1]), [unquote(x) for x in t[2:]]
        d, self.neu = self.d, True
        if art == "Y":
            d["jahre"][str(runde)] = int(t[0])
        elif art == "P":
            if t[5] == "1" and t[4] == "0" and t[0] not in d["spieler"]:
                d["ereignisse"].append([runde, "B", t[0]])
            d["spieler"][t[0]] = {"name": t[1], "volk": t[2], "mensch": t[3] == "1", "fremd": t[4] == "1"}
        elif art == "O":
            d["wunder"][t[0]] = [x for x in t[1].split("_-_") if x]
        elif art == "S":
            w = [int(x) for x in t[1:15]]
            for i, x in enumerate(d.get("basis", {}).get(t[0], [])):
                w[11 + i] += x
            d["runden"].setdefault(str(runde), {})[t[0]] = w
            d["jetzt"][t[0]] = {"forscht": t[15], "regierung": t[16]}
        elif art == "M":
            d["karte"][t[0]] = t[1]
        elif art == "E":
            d["ereignisse"].append([runde, *t])

    def speichere(self):
        self.lies()
        if not (self.neu and self.d["name"] and self.d["runden"]):
            return
        self.ordner.mkdir(parents=True, exist_ok=True)
        ziel = self.ordner / f"{self.d['name']}.json.gz"
        tmp = ziel.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps(self.d, separators=(",", ":")).encode(), 6))
        os.replace(tmp, ziel)
        self.neu = False


def lade(ordner, name):
    if not NAME.fullmatch(name):
        return None
    try:
        return json.loads(gzip.decompress((ordner / f"{name}.json.gz").read_bytes()))
    except (OSError, ValueError, EOFError):
        return None


def kurz(d):
    """Eintrag fuer die Ruhmeshalle, None solange die Partie noch offen ist."""
    ich = next((p for p, s in d["spieler"].items() if s["mensch"]), None)
    runden = sorted(map(int, d["runden"]))
    if ich is None or not runden:
        return None
    lebend = [r for r in runden if d["runden"][str(r)].get(ich, [0])[0]]
    besiegt = not d["runden"][str(runden[-1])].get(ich, [0])[0]
    if not lebend or not (besiegt or d["beendet"]):
        return None
    runde = lebend[-1]
    stand = d["runden"][str(runde)]
    punkte = stand[ich][1]
    return {"name": d["name"], "volk": d["spieler"][ich]["volk"], "runde": runde,
            "jahr": d["jahre"].get(str(runde)), "punkte": punkte, "stufe": d["stufe"],
            "wertung": punkte * d["stufe"] // 50, "besiegt": besiegt,
            "platz": 1 + sum(w[1] > punkte for w in stand.values()), "voelker": len(stand)}


_kurz = {}


def ruhmeshalle(ordner):
    liste = []
    for f in ordner.glob("*.json.gz") if ordner.is_dir() else ():
        zeit = f.stat().st_mtime_ns
        if _kurz.get(f, (0,))[0] != zeit:
            d = lade(ordner, f.name[:-8])
            _kurz[f] = (zeit, kurz(d) if d else None)
        if _kurz[f][1]:
            liste.append(_kurz[f][1])
    return sorted(liste, key=lambda e: (-e["wertung"], -e["punkte"]))[:50]
