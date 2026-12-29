"""Play several games at the same time and pack their logs as training data.

Usage: python training/run_games.py <name> <turns> <seed> [<seed> ...]
Needs a running server (docker compose up -d) and: pip install websockets
Environment: ADRESSE (default http://localhost:8080), BOT (mitspieler or conqueror), and everything
the players read, e.g. PARAMS='{"city_target": 40}', BUILDER=0 (old style), MODELL=gemma3:4b
A server allows only about four games at once.
"""
import os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
name, turns, seeds = sys.argv[1], sys.argv[2], sys.argv[3:]
bot = ROOT / "tests" / (os.environ.get("BOT", "mitspieler") + ".py")
running = []
for seed in seeds:
    out = ROOT / "logs" / f"{name}-{seed}"
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SEED=seed, RUNDEN=turns, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    env.setdefault("MODELL", "")
    with open(out / "out.txt", "wb") as f:
        running.append((out, subprocess.Popen([sys.executable, str(bot), str(out)], env=env, stdout=f, stderr=subprocess.STDOUT)))
    time.sleep(3)
for out, proc in running:
    code = proc.wait()
    print(f"== {out.name}: exit code {code}")
    for line in (out / "out.txt").read_text("utf-8", "replace").splitlines():
        if line.endswith("Punkte ") or line.endswith(" Punkte") or any(k in line for k in ("FEHLER", "Lessons", "BEENDET")):
            print("  ", line[:200])
subprocess.run([sys.executable, str(ROOT / "training" / "pack_games.py"), str(ROOT / "logs")], check=True)
