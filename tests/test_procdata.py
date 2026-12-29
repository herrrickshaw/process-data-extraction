import copy
import json
from pathlib import Path

import pytest

from procdata import checks, extract
from procdata.cli import main
from procdata.graph import Graph
from procdata.units import duty_kw, rating

EX = Path(__file__).parent.parent / "examples/butane_cooler/graph.json"


@pytest.fixture
def data():
    return json.loads(EX.read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,p,hi,lo,fv", [
    ("570/FV psig / 610/27.1 F", 570, 610, 27.1, True), ("440/FV psig / 180 F", 440, 180, None, True),
    ("10 barg / 100 C", 145.0, 212, None, False), ("", None, None, None, False), ("see datasheet", None, None, None, False)])
def test_rating(text, p, hi, lo, fv):
    r = rating(text)
    assert (r["pressure_psig"], r["t_max_f"], r["t_min_f"], r["full_vacuum"]) == (p, hi, lo, fv)


def test_duty():
    assert duty_kw("17.9 MMBTU/hr") == pytest.approx(5246, abs=1)
    assert duty_kw("2 MW") == 2000 and duty_kw(None) is None


def test_registers_reconcile_and_no_errors(data):
    g = Graph(data)
    regs = extract.registers(g)
    assert (len(regs["equipment"]), len(regs["instruments"]), len(regs["valves_and_fittings"])) == (9, 47, 44)
    issues = checks.run(g, regs)
    assert not [i for i in issues if i["severity"] == "error"]
    assert {i["message"].split()[0] for i in issues if i["code"] == "shutdown_mislabelled"} == {"PSD-2917", "ESD-3200"}


def test_limit_prompts(data):
    got = {(r["item"], r["high"], r["low"]) for r in extract.limit_checks(Graph(data))}
    assert ("E-234-010A", 570, 440) in got and ("E-234-009 -> E-234-010A", 610, 560) in got


def test_only_trip_is_upstream_of_water_cooler(data):
    packs = {p["node"]: p for p in extract.node_packs(Graph(data))}
    trips = [s for s in packs["E-234-010A"]["safeguards"] if s["level"] == "trip"]
    assert [(t["tag"], t["position"]) for t in trips] == [("TT-2917", "upstream")]
    assert packs["E-234-010A"]["relief"][0]["tag"] == "PSV-2907"
    assert next(s for s in packs["E-234-009"]["safeguards"] if s["tag"] == "TT-2911")["level"] == "alarm"


def test_missing_values_are_not_guessed(data):
    sim = extract.simulation_inputs(Graph(data))
    assert all(s[k] is None for s in sim["streams"] for k in ("composition", "flow_kg_h", "temperature_c", "pressure_bara"))
    assert len(sim["missing"]) == 12


def test_bad_graphs(data, tmp_path):
    with pytest.raises(ValueError):
        Graph({"nodes": []})
    broken = copy.deepcopy(data)
    broken["edges"][0]["target"] = "NOPE"
    g = Graph(broken)
    assert any(i["code"] == "dangling_edges" for i in checks.run(g, extract.registers(g)))
    for n in ("a", "b", "c", "d"):
        (tmp_path / n).mkdir()
        (tmp_path / n / "graph.json").write_text(json.dumps(broken))
    assert main([str(tmp_path), "--out", str(tmp_path / "o"), "--pilot", "2"]) == 1
    assert len(list((tmp_path / "o").iterdir())) == 2          # stopped after the pilot
    assert main([str(tmp_path), "--out", str(tmp_path / "p"), "--pilot", "2", "--force"]) == 1
    assert len(list((tmp_path / "p").iterdir())) == 4


def test_cli_writes_everything(tmp_path):
    assert main([str(EX), "--out", str(tmp_path)]) == 0
    names = {p.name for p in next(tmp_path.iterdir()).iterdir()}
    assert {"equipment.csv", "lines.csv", "instruments.csv", "valves_and_fittings.csv", "limit_checks.csv", "checks.csv", "hazop_node_packs.json", "simulation_inputs.json"} == names
