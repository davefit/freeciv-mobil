"""Pack the logs of finished games into training/games and list them in training/games.json.

Usage: python training/pack_games.py <folder that contains one folder per game>
"""
import gzip, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / "games.json"
games = {g["name"]: g for g in json.loads(INDEX.read_text("utf-8"))} if INDEX.exists() else {}
(HERE / "games").mkdir(exist_ok=True)
for log in sorted(Path(sys.argv[1]).glob("*/mitspieler.log")):
    text, name = log.read_text("utf-8", "replace"), log.parent.name
    if len(text) < 2000:
        continue
    (HERE / "games" / f"{name}.log.gz").write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    game = {
        "name": name,
        "last_turn": max([int(x) for x in re.findall(r"^\[ *(\d+)\]", text, re.M)] or [0]),
        "player": "CivConqueror" if "Army " in text else "CivPlayerOne",
        "gemma": bool(re.search(r"gemma\S* \(\d+ s\)", text)),
        "finished": "PARTIE BEENDET" in text,
    }
    scores = re.findall(r"^\[ *\d+\] +(.+?) \((\w[\w' -]*)\): (\d+) Punkte", text, re.M)
    if scores:
        game["final_scores"] = [{"leader": a, "nation": b, "score": int(c)} for a, b, c in scores]
    result = log.parent / "result.json"
    if result.exists():
        game["result"] = json.loads(result.read_text("utf-8"))
    games[name] = game
INDEX.write_text(json.dumps(sorted(games.values(), key=lambda g: g["name"]), indent=1, ensure_ascii=False) + "\n", "utf-8")
print(len(games), "games listed in", INDEX.name)
