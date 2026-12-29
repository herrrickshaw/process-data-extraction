"""Consistency checks, run on every graph. An 'error' stops the run unless --force."""


def run(g, regs):
    out = []
    add = lambda sev, code, msg: out.append(dict(severity=sev, code=code, message=msg))
    if g.dangling:
        add("error", "dangling_edges", f"{len(g.dangling)} connections point at items that do not exist")
    if not g.of("Equipment"):
        add("error", "no_equipment", "no equipment in the graph")
    if not any(e["type"] == "FLOWS_TO" for e in g.data["edges"]):
        add("error", "no_flow", "no pipe connections in the graph")
    for reg, types in (("equipment", ("Equipment",)), ("valves_and_fittings", ("Component",)), ("instruments", ("Instrument",))):
        if len(regs[reg]) != len(g.of(*types)):
            add("error", "count_mismatch", f"{reg}: {len(regs[reg])} rows for {len(g.of(*types))} items")
    segs = sum(r["segments"] for r in regs["lines"])
    if segs != len(g.of("PipeSegment")):
        add("error", "count_mismatch", f"lines: {segs} segments listed for {len(g.of('PipeSegment'))} on the graph")
    seen = {}
    for n in g.of("Equipment", "Instrument", "Component"):
        if n.get("tag"):
            seen.setdefault(n["tag"], []).append(n["id"])
    for t, ids in sorted(seen.items()):
        if len(ids) > 1:
            add("warning", "duplicate_tag", f"{t} appears {len(ids)} times")
    for n in g.of("Instrument"):
        # tag letters mislead here: PSD/ESD are shutdown logic, not pressure or voltage
        if (n.get("tag") or "").split("-")[0] in ("PSD", "ESD", "SDV") and (n["attributes"].get("variable") not in (None, "shutdown")):
            add("warning", "shutdown_mislabelled", f"{n['tag']} is labelled as '{n['attributes']['variable']}'; it is shutdown logic")
    low = [n["id"] for n in g.nodes.values() if (n.get("confidence") or 1) < 0.7]
    if low:
        add("warning", "low_confidence", f"{len(low)} items read with confidence below 0.7: " + ", ".join(g.name(i) for i in low[:8]))
    return out
