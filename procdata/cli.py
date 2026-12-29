"""python -m procdata GRAPH_OR_FOLDER --out OUT [--pilot 3] [--force]"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

from . import checks, extract
from .graph import Graph


def find(path):
    p = Path(path)
    return [p] if p.is_file() else sorted(p.rglob("graph.json"))


def write_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in r.items()} for r in rows)


def process(path, out):
    g = Graph.load(path)
    regs = extract.registers(g)
    issues = checks.run(g, regs)
    packs, limits, sim = extract.node_packs(g), extract.limit_checks(g), extract.simulation_inputs(g)
    out.mkdir(parents=True, exist_ok=True)
    for k, rows in regs.items():
        write_csv(out / f"{k}.csv", rows)
    write_csv(out / "limit_checks.csv", limits)
    write_csv(out / "checks.csv", issues)
    (out / "hazop_node_packs.json").write_text(json.dumps(packs, indent=1), encoding="utf-8")
    (out / "simulation_inputs.json").write_text(json.dumps(sim, indent=1), encoding="utf-8")
    return issues, regs, packs, limits, sim


def main(argv=None):
    ap = argparse.ArgumentParser(prog="procdata", description=__doc__)
    ap.add_argument("path")
    ap.add_argument("--out", default="out")
    ap.add_argument("--pilot", type=int, default=3, help="graphs to run first; the rest run only if these have no errors")
    ap.add_argument("--force", action="store_true", help="carry on past errors")
    a = ap.parse_args(argv)
    files = find(a.path)
    if not files:
        print(f"no graph.json found in {a.path}", file=sys.stderr)
        return 2
    t0, errors = time.time(), 0
    for i, f in enumerate(files, 1):
        name = f.parent.parent.name if f.parent.name == "kg" else f.parent.name or f.stem
        try:
            issues, regs, packs, limits, sim = process(f, Path(a.out) / f"{i:03d}_{name}")
        except (ValueError, KeyError) as e:
            issues, note = [dict(severity="error")], f"unreadable: {e}"
        else:
            note = f"{len(regs['equipment'])} equipment, {len(regs['instruments'])} instruments, {len(packs)} nodes, {len(limits)} limit prompts, {len(sim['missing'])} values missing"
        bad = sum(x["severity"] == "error" for x in issues)
        errors += bad
        el = time.time() - t0
        print(f"[{i}/{len(files)}] {100 * i // len(files)}% elapsed {el:.1f}s left {el / i * (len(files) - i):.1f}s | {name}: {note}; {bad} errors, {len(issues) - bad} warnings", flush=True)
        if i == min(a.pilot, len(files)) and errors and not a.force:
            print(f"stopped after the pilot of {i}: {errors} errors. Fix them or use --force.", file=sys.stderr)
            return 1
    return 1 if errors else 0
