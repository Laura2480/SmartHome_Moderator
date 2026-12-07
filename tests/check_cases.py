"""Controlla un file di casi prodotto da src/enumerate_cases.py.

    python tests/check_cases.py results/cases/home_1_c5_n5_claude-opus-5-5.json

Per ogni caso verifica che: lo stato (altri device + variabili della formula) copra tutta la casa con
valori ammessi; la formula sia falsa nello stato iniziale; l'esito coincida con la formula ricalcolata
sullo stato finale. Stampa anche quanti casi cadono dentro e fuori da ogni finestra TIME_IN.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import formula as fm  # noqa: E402
from house_render import house_index, load_homes  # noqa: E402


def minute(state: dict) -> int | None:
    if "time" not in state:
        return None
    h, m = state["time"].split(":")
    return int(h) * 60 + int(m)


def main() -> int:
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    index = house_index(load_homes(Path(record["meta"]["homes_file"]))[record["meta"]["home"]])
    expected = {".".join(k) for k, s in index.items() if s.get("type") != "enum" or s["options"]}
    problems: list[str] = []
    windows: collections.Counter = collections.Counter()
    for c in record["cases"]:
        cid = c["case_id"]
        forced = {k: v for k, v in c["initial_state"].items() if k != "time"}
        if set(forced) & set(c["other_devices_state"]):
            problems.append(f"{cid}: variabile sia forzata sia casuale")
        full = {**c["other_devices_state"], **forced}
        if set(full) != expected:
            problems.append(f"{cid}: lo stato non copre tutta la casa")
            continue
        for var, value in full.items():
            spec = index[tuple(var.split("."))]
            if spec["type"] == "enum":
                ok = value in spec["options"]
            else:
                items = value if isinstance(value, list) else [value]
                ok = all(int(spec["lowest"]) <= x <= int(spec["highest"]) for x in items)
            if not ok:
                problems.append(f"{cid}: valore {value!r} non ammesso per {var}")
        ast = fm.parse(c["formula"])
        if fm.evaluate(ast, c["initial_state"], minute(c["initial_state"])):
            problems.append(f"{cid}: formula vera nello stato iniziale")
        after = fm.evaluate(ast, c["resulting_state"], minute(c["resulting_state"]))
        if after != c["formula_true_after"] or (c["outcome"] == "not_allowed") != after:
            problems.append(f"{cid}: esito incoerente con lo stato finale")
        for atom, truth in c["atoms_before"].items():
            if atom.startswith("TIME_IN"):
                windows[(c["property_id"], atom, "dentro" if truth else "fuori")] += 1

    print(f"{len(record['cases'])} casi, {len(expected)} variabili per stato, {len(problems)} problemi")
    for p in problems[:20]:
        print("  ", p)
    for (pid, atom, where), n in sorted(windows.items()):
        print(f"  {pid} {atom}: {n} casi {where}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
