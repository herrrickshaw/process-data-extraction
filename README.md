# Process data extraction

Turns a converted P&ID into process data an engineer can check: registers, design-limit prompts, HAZOP node packs, and a list of what a simulator still needs.

It starts from `graph.json`, the output of Scott Duncan's [P&ID to Knowledge Graph](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph) (MIT). That tool reads the drawing. This one does the step after it.

> **Screening aid, not a HAZOP.** Every output needs review by a qualified engineer. Tested on one public drawing so far.

## Use it

Python 3.10 or newer, no other packages.

```bash
pip install -e .
procdata examples/butane_cooler/graph.json --out out
procdata work/ --out out --pilot 3      # a folder: runs 3 first, stops if they have errors
```

Progress, time elapsed and time left are printed for each drawing.

## What you get

| File | Contents |
|---|---|
| `equipment.csv`, `lines.csv`, `instruments.csv`, `valves_and_fittings.csv` | Registers, each traceable to its sheet |
| `limit_checks.csv` | Questions raised by the printed ratings, such as a 570 psig shell beside 440 psig tubes |
| `hazop_node_packs.json` | Per item: feeds, outlets, ratings, relief devices, and each safeguard as a trip, an alarm or an indication, upstream or downstream |
| `simulation_inputs.json` | Duties and connections found, and every missing flow, composition, temperature and pressure |
| `checks.csv` | Consistency checks |

Missing values are listed and left empty. They are never guessed.

## Consistency checks

Errors stop the run: broken connections, no equipment, no flow, or register counts that don't match the graph. Warnings cover duplicate tags, low-confidence readings, and shutdown tags (PSD, ESD, SDV) that the converter labelled as pressure or voltage. Trips are recognised from the signal's purpose, not from tag letters.

## Example

`examples/butane_cooler` holds the graph and the reading of a published butane cooler P&ID, plus a NeqSim model written by hand for four cooling failures. The operating conditions in that model are assumed. The drawing itself is not included; see [SOURCES.md](docs/SOURCES.md).

## Limits

- It reads the graph, so it inherits any misreading of the drawing.
- It does not build the simulation model. It lists what you need to build one.
- The graph doesn't say which side of an exchanger a stream enters, so temperature prompts compare against the higher-rated side. Real mismatches on the other side can be missed.
- Safeguards on connected drawings are not seen.
