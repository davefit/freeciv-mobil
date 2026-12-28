"""Let CivPlayerOne learn: play, review lost games, try the lessons, keep only what plays better.

Usage: python tests/training.py [generations] [output folder]
Every generation plays the best known strategy and a changed one on the same maps with the same luck.
The change comes from the lessons of the previous lost games, or is a random try when there are none.
Environment: ADRESSE, RUNDEN (turns per game), STUFE, as in mitspieler.py; MAPS (maps per generation)
"""
import json, os, random, subprocess, sys, time
from pathlib import Path
import learning

BOT = Path(__file__).resolve().parent / "mitspieler.py"
MAPS = int(os.environ.get("MAPS", "2"))
MARGIN = 1.03                                       # a change must score 3 % more to be kept
LIMIT = int(os.environ.get("LIMIT", "900"))         # seconds per game


def play(jobs, folder):
    """Run several games at the same time. jobs: [(label, params, seed)] -> {(label, seed): result}"""
    running = []
    for label, params, seed in jobs:
        out = folder / f"{label}-{seed}"
        out.mkdir(parents=True, exist_ok=True)
        (out / "result.json").unlink(missing_ok=True)
        env = dict(os.environ, SEED=str(seed), PARAMS=json.dumps(params), PYTHONIOENCODING="utf-8")
        env.setdefault("MODELL", "")
        proc = subprocess.Popen([sys.executable, str(BOT), str(out)], env=env,
                                stdout=open(out / "out.txt", "wb"), stderr=subprocess.STDOUT)
        running.append((label, seed, out, proc))
        time.sleep(3)
    end, results = time.time() + LIMIT, {}
    for label, seed, out, proc in running:
        try:
            proc.wait(max(1, end - time.time()))
            results[label, seed] = json.loads((out / "result.json").read_text("utf-8"))
        except (subprocess.TimeoutExpired, OSError, ValueError) as err:
            proc.kill()
            print(f"  {label} on map {seed}: no result ({err!r})"[:200], flush=True)
    return results


def main():
    generations = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    folder = Path(sys.argv[2] if len(sys.argv) > 2 else "training").resolve()
    memory, rng = learning.load(), random.Random()
    pending = memory.get("pending", [])
    for g in range(1, generations + 1):
        best = memory["best"]
        trial = learning.adjust(best, pending)
        if trial == best:
            pending, trial = [], learning.mutate(best, rng)
        seeds = [rng.randrange(1, 10 ** 6) for _ in range(MAPS)]
        results = play([(n, p, s) for s in seeds for n, p in (("best", best), ("trial", trial))], folder / f"gen{g}")
        # Only maps that both finished count, otherwise the comparison is unfair
        both = [s for s in seeds if ("best", s) in results and ("trial", s) in results]
        if not both:
            print(f"Generation {g}: no complete comparison", flush=True)
            continue
        mean = {n: round(sum(results[n, s]["fitness"] for s in both) / len(both), 3) for n in ("best", "trial")}
        # Judge by the own score on the same maps. The share of the rivals' score also rises when
        # a rival falls apart in a civil war, which has nothing to do with our strategy.
        score = {n: round(sum(results[n, s]["score"] for s in both) / len(both), 1) for n in ("best", "trial")}
        better = score["trial"] > score["best"] * MARGIN
        changed = {k: [best[k], trial[k]] for k in best if best[k] != trial[k]}
        reasons = sorted({c[0] for c in pending}) or ["trying something new"]
        print(f"Generation {g}: score {score['best']} -> {score['trial']}, share {mean['best']} -> {mean['trial']}: {'kept' if better else 'rejected'}; "
              f"{', '.join(reasons)}; {changed}", flush=True)
        memory["games"].append({"maps": both, "best": mean["best"], "trial": mean["trial"], "kept": better, "score": score,
                                "reasons": reasons, "changed": changed})
        winner = "trial" if better else "best"
        memory["best"], memory["fitness"] = (trial if better else best), mean[winner]
        # Learn from the lost games of the better one; do not repeat a change that was just rejected
        votes = {}
        for s in both:
            for reason, name, direction in results[winner, s]["lessons"]:
                votes.setdefault(name, []).append((reason, name, direction))
        fresh = [v[0] for name, v in votes.items() if len({c[2] for c in v}) == 1]
        if not better:
            fresh = [c for c in fresh if c[1] not in changed]
        pending = rng.sample(fresh, min(3, len(fresh)))
        memory["pending"] = pending
        learning.save(memory)


if __name__ == "__main__":
    main()
