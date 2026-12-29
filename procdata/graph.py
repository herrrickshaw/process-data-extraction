"""Load graph.json from ScottDuncanAI/PID-to-Knowledge-Graph and walk it."""
import json
from collections import defaultdict

REQUIRED = ("nodes", "edges")


class Graph:
    def __init__(self, data):
        missing = [k for k in REQUIRED if k not in data]
        if missing:
            raise ValueError(f"not a P&ID graph: missing {missing}")
        self.data = data
        self.nodes = {n["id"]: n for n in data["nodes"]}
        if len(self.nodes) != len(data["nodes"]):
            raise ValueError("duplicate node ids")
        self.out, self.inn = defaultdict(list), defaultdict(list)
        self.dangling = []
        for e in data["edges"]:
            if e["source"] not in self.nodes or e["target"] not in self.nodes:
                self.dangling.append(e.get("id"))
                continue
            self.out[e["source"]].append(e)
            self.inn[e["target"]].append(e)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def of(self, *types):
        return [n for n in self.nodes.values() if n["type"] in types]

    def name(self, i):
        n = self.nodes[i]
        return n.get("tag") or n.get("name") or n.get("label") or i

    def near(self, start, forward=True):
        """Ids reached along FLOWS_TO, stopping at the next equipment, boundary or sheet edge."""
        adj, end = (self.out, "target") if forward else (self.inn, "source")
        seen, stack, stops = set(), [start], []
        while stack:
            for e in adj[stack.pop()]:
                j = e[end]
                if e["type"] != "FLOWS_TO" or j in seen or j == start:
                    continue
                seen.add(j)
                if self.nodes[j]["type"] in ("Equipment", "Boundary", "OffPageConnector"):
                    stops.append(j)
                else:
                    stack.append(j)
        return seen, stops
