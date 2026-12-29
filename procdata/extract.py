"""Registers, design-limit checks, HAZOP node packs and simulation gaps."""
from .units import duty_kw, rating

HEAT = ("cooler", "heater", "heat_exchanger", "boiler", "furnace")


def _a(n, k):
    return (n.get("attributes") or {}).get(k)


def _sheet(n):
    return ", ".join(s.replace("SHEET:", "") for s in n.get("sheets", []))


def ratings(n):
    """One rating per printed side: {'design': {...}} or {'design_shell':..., 'design_tube':...}"""
    return {k: rating(v) for k, v in (n.get("attributes") or {}).items() if k.startswith("design") and v}


def registers(g):
    eq = []
    for n in g.of("Equipment"):
        r = ratings(n)
        eq.append(dict(tag=g.name(n["id"]), kind=n.get("kind"), name=n.get("name"), duty_kw=duty_kw(_a(n, "duty")),
                       ratings="; ".join(f"{k}: {(n['attributes'])[k]}" for k in r), sheet=_sheet(n), confidence=n.get("confidence")))
    lines = {}
    for n in g.of("PipeSegment"):
        key = (_a(n, "line_number") or f"(no number) {_a(n, 'line_id')}", _sheet(n))
        lines.setdefault(key, dict(line_number=key[0], size=_a(n, "size"), service=_a(n, "service"), segments=0, sheet=key[1]))["segments"] += 1
    comp = [dict(tag=n.get("tag") or "", kind=n.get("kind"), size=_a(n, "size"), normal_position=_a(n, "normal_position"),
                 set_pressure=_a(n, "set_pressure"), sheet=_sheet(n), id=n["id"]) for n in g.of("Component")]
    ins = []
    for n in g.of("Instrument"):
        at = [g.name(e["target"]) for e in g.out[n["id"]] if e["type"] == "MEASURES"]
        ins.append(dict(tag=n.get("tag") or "", kind=n.get("kind"), location=_a(n, "location"), senses=", ".join(at),
                        alarm=_a(n, "alarm"), notes=_a(n, "notes") or n.get("notes"), sheet=_sheet(n), id=n["id"]))
    return dict(equipment=eq, lines=list(lines.values()), valves_and_fittings=comp, instruments=ins)


def limit_checks(g):
    """Questions raised by printed ratings alone. They are prompts, not findings."""
    out = []
    for n in g.of("Equipment"):
        r = ratings(n)
        sides = [(k, v) for k, v in r.items() if v["pressure_psig"]]
        for i, (k1, a) in enumerate(sides):
            for k2, b in sides[i + 1:]:
                hi, lo = max(a["pressure_psig"], b["pressure_psig"]), min(a["pressure_psig"], b["pressure_psig"])
                if hi > lo:
                    out.append(dict(item=g.name(n["id"]), check="side pressures differ", high=hi, low=lo, unit="psig", ratio=round(hi / lo, 2),
                                    question="Is a tube leak or rupture into the lower-rated side covered, including connected piping?"))
    for e in g.data["edges"]:
        if e["type"] != "FEEDS" or e["source"] not in g.nodes or e["target"] not in g.nodes:
            continue
        up, dn = (ratings(g.nodes[e[k]]) for k in ("source", "target"))
        tu = [v["t_max_f"] for v in up.values() if v["t_max_f"] is not None]
        td = [(k, v["t_max_f"]) for k, v in dn.items() if v["t_max_f"] is not None]
        # which side is fed is not on the graph, so compare with the hottest-rated side: fewer, surer prompts
        if len(up) == 1 and td and tu[:1] and tu[0] > max(t for _, t in td):
            hot = max(t for _, t in td)
            out.append(dict(item=f"{g.name(e['source'])} -> {g.name(e['target'])}", check="downstream rated for lower temperature",
                            high=tu[0], low=hot, unit="F", ratio=None,
                            question="If upstream cooling is lost, can the stream arrive above the downstream limit, and what stops it?"))
    return out


def _trips(g, i, depth=6):
    """Does the signal chain starting at i pass a trip? Uses the signal's purpose, never the tag letters."""
    seen, stack = {i}, [(i, 0)]
    while stack:
        j, d = stack.pop()
        for e in g.out[j]:
            if e["type"] == "TRIPS" or (e["type"] == "SIGNAL_TO" and _a(e, "purpose") == "trip"):
                return True
            if e["type"] == "SIGNAL_TO" and e["target"] not in seen and d < depth:
                seen.add(e["target"])
                stack.append((e["target"], d + 1))
    return False


def _alarms(g, i):
    out = [_a(g.nodes[i], "alarm")] + [_a(g.nodes[e["target"]], "alarm") for e in g.out[i] if e["type"] == "SIGNAL_TO"]
    for e in g.out[i]:  # one step further, e.g. transmitter -> logic -> indicator
        if e["type"] == "SIGNAL_TO":
            out += [_a(g.nodes[f["target"]], "alarm") for f in g.out[e["target"]] if f["type"] == "SIGNAL_TO"]
    return sorted({x for x in out if x})


def node_packs(g):
    """One pack per item of process equipment that has process lines."""
    packs = []
    for n in g.of("Equipment"):
        i = n["id"]
        if any(e["type"] == "PART_OF" and g.nodes[e["target"]]["type"] == "Equipment" for e in g.out[i]):
            continue
        us, ups = g.near(i, False)
        ds, dns = g.near(i, True)
        if not ups and not dns:
            continue
        region = us | ds | {i}
        parts = {e["source"] for e in g.inn[i] if e["type"] == "PART_OF"}
        where = {}
        for j in region | parts:
            side = "on item" if j == i or j in parts else "both sides" if j in us and j in ds else "upstream" if j in us else "downstream"
            for e in g.inn[j]:
                if e["type"] == "MEASURES":
                    where[e["source"]] = side
        guards = []
        for s in sorted(where, key=g.name):
            trip, al = _trips(g, s), _alarms(g, s)
            guards.append(dict(tag=g.name(s), kind=g.nodes[s].get("kind"), position=where[s], alarm=",".join(al), trip=trip,
                               level="trip" if trip else "alarm" if al else "indication"))
        relief = [dict(tag=g.name(j), set_pressure=_a(g.nodes[j], "set_pressure"), case=_a(g.nodes[j], "case"))
                  for j in sorted(region) if g.nodes[j].get("kind") in ("relief_valve", "rupture_disc")]
        packs.append(dict(node=g.name(i), kind=n.get("kind"), feeds=sorted({g.name(x) for x in ups}), outlets=sorted({g.name(x) for x in dns}),
                          ratings={k: n["attributes"][k] for k in ratings(n)}, safeguards=guards, relief=relief,
                          valves_without_position=sum(1 for j in region if (g.nodes[j].get("kind") or "").endswith("valve")
                                                      and g.nodes[j].get("kind") not in ("check_valve", "relief_valve", "control_valve")
                                                      and not _a(g.nodes[j], "normal_position"))))
    return packs


def simulation_inputs(g):
    """What the drawing gives a simulator and what it does not. Missing values stay None: never guessed."""
    eq = [dict(tag=g.name(n["id"]), kind=n.get("kind"), duty_kw=duty_kw(_a(n, "duty")), feeds_to=[g.name(e["target"]) for e in g.out[n["id"]] if e["type"] == "FEEDS"])
          for n in g.of("Equipment") if any(e["type"] == "FEEDS" for e in g.out[n["id"]] + g.inn[n["id"]])]
    streams = [dict(name=n.get("name"), direction=_a(n, "direction"), line=_a(n, "line_number"), composition=None, flow_kg_h=None, temperature_c=None, pressure_bara=None)
               for n in g.of("OffPageConnector")]
    gaps = [f"{s['name']} ({s['line']}): {k}" for s in streams if s["direction"] == "in" for k in ("composition", "flow_kg_h", "temperature_c", "pressure_bara")]
    gaps += [f"{e['tag']}: duty" for e in eq if e["kind"] in HEAT and e["duty_kw"] is None]
    return dict(equipment=eq, streams=streams, missing=gaps)
