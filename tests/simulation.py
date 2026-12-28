"""Laesst eine ganze Partie nur mit KI-Nationen laufen und wertet sie aus.

Aufruf im Container:  python3 tests/simulation.py [Ausgabeordner]
Nur auswerten (punkte.log und server.log im Ordner):  ... simulation.py Ordner --auswerten
Einstellbar ueber Umgebungsvariablen: NATIONEN, RUNDEN, STUFE, MAX_SEKUNDEN, SEED
"""
import collections, os, re, shutil, subprocess, sys, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
AUS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/simulation").resolve()
NATIONEN = int(os.environ.get("NATIONEN", "5"))
RUNDEN = int(os.environ.get("RUNDEN", "400"))
STUFE = os.environ.get("STUFE", "normal")
MAX_SEKUNDEN = int(os.environ.get("MAX_SEKUNDEN", "3600"))
SEED = os.environ.get("SEED", "")


def skript():
    """Die echten Startwerte aus config/game.serv, danach die Werte fuer den KI-Lauf."""
    zeilen = (BASE / "config" / "game.serv").read_text("utf-8").splitlines()
    zeilen += ["set minplayers 0", f"set aifill {NATIONEN}", STUFE, f"set endturn {RUNDEN}",
               "set saveturns 25", "set scorelog enabled", "set scoreloglevel ALL",
               f"set scorefile {AUS / 'punkte.log'}", "set timeout -1"]
    if SEED:
        zeilen += [f"set mapseed {SEED}", f"set gameseed {SEED}"]
    return "\n".join(zeilen + ["show changed", "list players", "start"]) + "\n"


def spielen():
    AUS.mkdir(parents=True, exist_ok=True)
    (AUS / "saves").mkdir(exist_ok=True)
    (AUS / "punkte.log").unlink(missing_ok=True)
    (AUS / "partie.serv").write_text(skript(), "utf-8")
    env = dict(os.environ, FREECIV_DATA_PATH=str(BASE / "rulesets"),
               FREECIV_SAVE_PATH=str(AUS / "saves"), FREECIV_SCENARIO_PATH=str(BASE / "scenarios"))
    beginn = time.time()
    with open(AUS / "server.log", "wb") as out:
        proc = subprocess.Popen(
            [os.environ.get("FREECIV_BIN", "freeciv-web"), "--debug", "2", "--port", "6500",
             "--bind", "127.0.0.1", "--Announce", "none", "--exit-on-end", "--type", "singleplayer",
             "--read", str(AUS / "partie.serv"), "--saves", str(AUS / "saves"),
             "--scenarios", str(BASE / "scenarios")],
            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, cwd=AUS)
        zuletzt, gemeldet = 0, time.time()
        while proc.poll() is None:
            time.sleep(1)
            runde = letzte_runde()
            if runde >= zuletzt + 25:
                zuletzt = runde
                print(f"Runde {runde} nach {time.time() - beginn:.0f} s", flush=True)
            if not runde and time.time() - beginn > 90:
                print("Die Partie startet nicht.")
                proc.kill()
            if time.time() - beginn > MAX_SEKUNDEN:
                print("Zeitlimit erreicht, Partie wird beendet.")
                proc.terminate()
                break
        code = proc.wait(30)
    return code, time.time() - beginn


def letzte_runde():
    try:
        treffer = re.findall(r"^turn (\d+)", (AUS / "punkte.log").read_text("utf-8", "replace"), re.M)
        return int(treffer[-1]) if treffer else 0
    except OSError:
        return 0


def auswerten(code, dauer):
    tags, namen, weg = {}, {}, {}
    daten = collections.defaultdict(dict)       # (Spieler, Wert) -> Runde -> Zahl
    datei = AUS / "punkte.log"
    for zeile in datei.read_text("utf-8", "replace").splitlines() if datei.exists() else []:
        t = zeile.split(" ", 3)
        if t[0] == "tag":
            tags[t[1]] = t[2]
        elif t[0] == "addplayer":
            namen[t[2]] = t[3]
        elif t[0] == "delplayer":
            weg[t[2]] = int(t[1])
        elif t[0] == "data":
            wert, spieler, zahl = t[2], *t[3].split()
            daten[spieler, tags.get(wert, wert)][int(t[1])] = int(zahl)
    runde = letzte_runde()
    print(f"\nEnde in Runde {runde}, Dauer {dauer:.0f} s, Exitcode {code}")
    werte = sorted({w for _, w in daten})
    print("Verfuegbare Werte:", ", ".join(werte))

    def ende(p, w):
        reihe = daten.get((p, w))
        return reihe[max(reihe)] if reihe else 0

    print("\n== Endstand")
    for p in sorted(namen, key=lambda p: -ende(p, "score")):
        print(f"{namen[p]:<28}", *(f"{w}={ende(p, w)}" for w in
              ("score", "cities", "pop", "techs", "munits", "wonders", "gold", "culture")),
              f"ausgeschieden in Runde {weg[p]}" if p in weg else "")
    print("\n== Punkteverlauf")
    for r in list(range(25, runde, 25)) + [runde]:
        print(f"{r:>4}", *(f"{namen[p]}:{daten[p, 'score'].get(r, '-')}" for p in namen))

    log = (AUS / "server.log").read_text("utf-8", "replace").splitlines()
    muster = re.compile(r"assert|error|fehler|segfault|abort|lua|in \w+\(\) \[", re.I)
    arten = collections.Counter(re.sub(r"\d+", "#", z) for z in log if muster.search(z))
    print(f"\n== Auffaelligkeiten im Serverprotokoll ({sum(arten.values())} Zeilen)")
    for z, n in arten.most_common(25):
        print(f"{n:>5}x {z[:220]}")
    print("\n== Letzte Zeilen")
    print("\n".join(log[-25:]))


if __name__ == "__main__":
    if "--auswerten" in sys.argv:
        auswerten(None, 0)
        sys.exit(0)
    if not shutil.which(os.environ.get("FREECIV_BIN", "freeciv-web")):
        sys.exit("freeciv-web fehlt, bitte im Container starten.")
    ergebnis = spielen()
    auswerten(*ergebnis)
    sys.exit(0 if ergebnis[0] == 0 else 1)
