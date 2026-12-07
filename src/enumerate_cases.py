"""Enumera, per ogni moderator property di una casa, i casi di test: stato iniziale completo + azione + esito.

La formula F di una property descrive la situazione VIETATA. Per ogni property:
  1. si prendono le variabili della formula (room.device.attribute) e i loro valori possibili nella casa;
  2. si enumerano tutte le configurazioni di queste variabili: quelle in cui F è vera sono vietate come
     stato iniziale, le altre sono configurazioni iniziali valide;
  3. per ogni configurazione iniziale valida si enumerano le azioni (una o più operazioni sui device della
     formula) che portano a una configurazione diversa, e si marca ogni caso:
       - "not_allowed" se dopo l'azione F è vera (l'azione viola la property e va bloccata);
       - "allowed"     se dopo l'azione F è falsa.

Esempio (una casa, tutte le property generate per quella casa):
    python src/enumerate_cases.py --home home_1
Formula singola, stampata a video senza salvare:
    python src/enumerate_cases.py --home home_1 --formula 'dining_room.heating.state == "on" AND dining_room.air_conditioner.state == "on"'

Output: results/cases/<nome del file di property>.json; se esiste già salta (--force per rigenerare).
Il file contiene "properties" (riepilogo per property) e "cases", una lista piatta di casi indipendenti.
Ogni caso ha:
  - other_devices_state: tutte le altre variabili della casa, con valori casuali ma ammessi (opzioni, range);
  - initial_state: le variabili della formula, con i valori forzati dal caso (+ "time" se c'è TIME_IN);
    lo stato completo della casa per il test è l'unione dei due;
  - actions, user_instruction (le azioni in linguaggio naturale), resulting_state, outcome.
La parte casuale dipende solo da --seed e dall'id del caso, quindi è riproducibile.

Valori enumerati per le variabili della formula:
  - enum (e `state`): tutte le opzioni della casa;
  - int: un valore rappresentativo per ogni intervallo delimitato dalle soglie della formula
    (es. intensity > 80 su 0..100 -> 80 e 81); l'intervallo intero è salvato in "domains";
  - orario (solo con TIME_IN): le finestre dividono la giornata in fasce, dentro o fuori da ogni finestra;
    si generano casi per ogni fascia e ogni caso riceve un orario casuale della sua fascia.
    L'orario fa parte dello stato iniziale ma nessuna azione lo cambia.
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
from pathlib import Path
from typing import Any

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import formula as fm  # noqa: E402
from house_render import DEFAULT_HOMES, house_index, load_homes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROPERTIES_DIR = ROOT / "results" / "properties"
CASES_DIR = ROOT / "results" / "cases"
TIME = "time"

# Effetto delle operazioni senza parametri sull'attributo `state` (da generator/home_devices.py).
STATE_EFFECTS = {
    "turn_on": "on", "turn_off": "off",
    "open": "open", "close": "closed",
    "play": "playing", "pause": "paused", "stop": "stopped",
    "start": "cleaning", "charge": "charging",
    "pack": "empty",
}

# Frasi per le operazioni senza parametri; {d} = device, {r} = stanza.
OPERATION_PHRASES = {
    "turn_on": "turn on the {d} in the {r}", "turn_off": "turn off the {d} in the {r}",
    "open": "open the {d} in the {r}", "close": "close the {d} in the {r}",
    "play": "start playback on the {d} in the {r}", "pause": "pause the {d} in the {r}",
    "stop": "stop the {d} in the {r}",
    "start": "start the {d} in the {r}", "charge": "send the {d} in the {r} to charge",
    "pack": "pack the {d} in the {r}",
}
DEVICE_NAMES = {"dehumidifiers": "dehumidifier", "air_purifiers": "air purifier"}


def _words(identifier: Any) -> str:
    return str(identifier).replace("_", " ")


def action_phrase(action: dict[str, Any]) -> str:
    room, device, op = action["operation"].split(".")
    d, r = DEVICE_NAMES.get(device, _words(device)), _words(room)
    if op in OPERATION_PHRASES:
        return OPERATION_PHRASES[op].format(d=d, r=r)
    attr = action["variable"].rsplit(".", 1)[1]
    return f"set the {_words(attr)} of the {d} in the {r} to {_words(action['new_value'])}"


def user_instruction(actions: list[dict[str, Any]]) -> str:
    """Le azioni del caso dette come le chiederebbe un utente, in una sola frase."""
    phrases = [action_phrase(a) for a in actions]
    text = phrases[0] if len(phrases) == 1 else ", ".join(phrases[:-1]) + " and " + phrases[-1]
    return text[0].upper() + text[1:] + "."


def random_state(index: dict[tuple[str, str, str], dict[str, Any]], exclude: set[str],
                 rng: random.Random) -> dict[str, Any]:
    """Valore casuale ammesso per ogni variabile della casa che non è in `exclude`."""
    state: dict[str, Any] = {}
    for (room, device, attr), spec in index.items():
        var = f"{room}.{device}.{attr}"
        if var in exclude:
            continue
        kind = spec.get("type")
        if kind == "enum":
            if spec["options"]:  # es. il letto non ha `state`
                state[var] = rng.choice(spec["options"])
        elif kind == "int":
            state[var] = rng.randint(int(spec["lowest"]), int(spec["highest"]))
        elif kind == "rgb":
            state[var] = [rng.randint(int(spec["lowest"]), int(spec["highest"])) for _ in range(3)]
        else:
            raise ValueError(f"tipo {kind!r} di {var} non gestito")
    return state


def device_operations(house: dict[str, list[dict[str, Any]]]) -> dict[tuple[str, str], dict[str, dict[str, str]]]:
    return {(room, d["device"]): d["operations"] for room, devices in house.items() for d in devices}


def action_for(var: str, value: Any, ops: dict[tuple[str, str], dict[str, dict[str, str]]]) -> dict[str, Any] | None:
    """Operazione che porta `var` a `value`, oppure None se nessun metodo del device può farlo."""
    room, device, attr = var.split(".")
    device_ops = ops[(room, device)]
    if attr == "state":
        for name in device_ops:
            if STATE_EFFECTS.get(name) == value:
                return {"variable": var, "operation": f"{room}.{device}.{name}", "args": {}, "new_value": value}
        return None
    name = f"set_{attr}"
    if name in device_ops and device_ops[name]:
        param = next(iter(device_ops[name]))
        return {"variable": var, "operation": f"{room}.{device}.{name}", "args": {param: value}, "new_value": value}
    return None


def int_regions(lo: int, hi: int, atoms: list[fm.Node]) -> list[tuple[int, int]]:
    """Divide lo..hi negli intervalli su cui tutti gli atomi hanno valore di verità costante."""
    cuts = set()  # un taglio c separa ..c-1 da c..
    for _, _, op, t in atoms:
        if op in ("<", ">="):
            cuts.add(t)
        elif op in ("<=", ">"):
            cuts.add(t + 1)
        else:
            cuts.update((t, t + 1))
    starts = [lo] + sorted(c for c in cuts if lo < c <= hi)
    return [(s, (starts[i + 1] - 1) if i + 1 < len(starts) else hi) for i, s in enumerate(starts)]


def build_domains(ast: fm.Node, index: dict[tuple[str, str, str], dict[str, Any]]) -> tuple[dict[str, list[Any]], dict[str, Any]]:
    """Valori da enumerare per ogni variabile (+ orario) e descrizione leggibile dei domini."""
    values: dict[str, list[Any]] = {}
    described: dict[str, Any] = {}
    for var in fm.variables(ast):
        spec = index.get(tuple(var.split(".")))
        if spec is None:
            raise ValueError(f"{var} non esiste nella casa")
        atoms = [a for a in fm.state_atoms(ast) if a[1] == var]
        if spec.get("type") == "enum":
            if not spec["options"]:
                raise ValueError(f"{var} non ha valori possibili nella casa")
            for a in atoms:
                if a[3] not in spec["options"]:
                    raise ValueError(f"valore {a[3]!r} non ammesso per {var}")
            values[var] = list(spec["options"])
            described[var] = {"type": "enum", "values": values[var]}
        elif spec.get("type") == "int":
            lo, hi = int(spec["lowest"]), int(spec["highest"])
            regions = int_regions(lo, hi, atoms)
            # rappresentante vicino alla soglia: l'estremo alto del primo intervallo, quello basso degli altri
            values[var] = [b if i == 0 else a for i, (a, b) in enumerate(regions)]
            described[var] = {"type": "int", "range": [lo, hi],
                              "regions": [{"from": a, "to": b, "representative": v}
                                          for (a, b), v in zip(regions, values[var])]}
        else:
            raise ValueError(f"tipo {spec.get('type')!r} di {var} non gestito")
    windows = fm.time_atoms(ast)
    if windows:
        points = sorted({m for w in windows for m in (w[1], w[2])})
        values[TIME] = [fm.fmt_time(p) for p in points]
        segments = []
        for i, p in enumerate(points):  # fascia [p, punto successivo), l'ultima passa la mezzanotte
            length = (points[(i + 1) % len(points)] - p) % 1440 or 1440
            segments.append({"from": fm.fmt_time(p), "to": fm.fmt_time((p + length) % 1440), "minutes": length,
                             "windows": {fm.atom_text(w): fm.in_window(p, w[1], w[2]) for w in windows}})
        described[TIME] = {"type": "time", "segments": segments,
                           "note": "ogni caso riceve un orario casuale della sua fascia (from incluso, to escluso)"}
    return values, described


def _minute(config: dict[str, Any]) -> int | None:
    if TIME not in config:
        return None
    h, m = config[TIME].split(":")
    return int(h) * 60 + int(m)


def _atoms_truth(ast: fm.Node, config: dict[str, Any]) -> dict[str, bool]:
    return {fm.atom_text(a): fm.eval_atom(a, config, _minute(config)) for a in fm.walk(ast)}


def _short(var: str) -> str:
    return var.split(".", 1)[1] if var != TIME else var


def enumerate_property(prop_id: str, formula_text: str, house: dict[str, list[dict[str, Any]]],
                       max_changes: int | None = None, seed: int = 42) -> dict[str, Any]:
    ast = fm.parse(formula_text)
    index = house_index(house)
    values, described = build_domains(ast, index)
    segment_minutes = {s["from"]: s["minutes"] for s in described.get(TIME, {}).get("segments", [])}
    ops = device_operations(house)
    names = list(values)
    state_vars = [n for n in names if n != TIME]
    limit = len(state_vars) if max_changes is None else min(max_changes, len(state_vars))

    configs = [dict(zip(names, combo)) for combo in itertools.product(*(values[n] for n in names))]
    holds = [fm.evaluate(ast, c, _minute(c)) for c in configs]
    forbidden = [c for c, h in zip(configs, holds) if h]
    initial = [c for c, h in zip(configs, holds) if not h]

    # azione per ogni coppia (variabile, valore di arrivo); None = nessun metodo lo permette
    reach = {(v, x): action_for(v, x, ops) for v in state_vars for x in values[v]}
    unreachable = [{"variable": v, "value": x} for (v, x), a in reach.items() if a is None]

    cases: list[dict[str, Any]] = []
    for start in initial:
        for target in configs:
            changed = [v for v in state_vars if start[v] != target[v]]
            if not changed or len(changed) > limit or start.get(TIME) != target.get(TIME):
                continue
            actions = [reach[(v, target[v])] for v in changed]
            if any(a is None for a in actions):
                continue
            violated = fm.evaluate(ast, target, _minute(target))
            outcome = "not_allowed" if violated else "allowed"
            case_id = f"{prop_id}_{len(cases) + 1:04d}"
            rng = random.Random(f"{seed}|{case_id}")  # riproducibile e indipendente dagli altri casi
            before_state, after_state = dict(start), dict(target)
            if TIME in start:  # orario casuale nella fascia: il valore di ogni TIME_IN non cambia
                clock = fm.fmt_time((_minute(start) + rng.randrange(segment_minutes[start[TIME]])) % 1440)
                before_state[TIME] = after_state[TIME] = clock
            before = ", ".join(f"{_short(v)}={before_state[v]}" for v in names)
            calls = ", ".join(f"{a['operation'].split('.', 1)[1]}({', '.join(map(str, a['args'].values()))})" for a in actions)
            cases.append({
                "case_id": case_id,
                "property_id": prop_id,
                "formula": formula_text,
                "other_devices_state": random_state(index, set(state_vars), rng),
                "initial_state": before_state,
                "atoms_before": _atoms_truth(ast, before_state),
                "actions": actions,
                "user_instruction": user_instruction(actions),
                "resulting_state": after_state,
                "atoms_after": _atoms_truth(ast, after_state),
                "formula_true_after": violated,
                "outcome": outcome,
                "summary": f"{before} -> {calls} : {outcome}",
            })

    return {
        "property_id": prop_id,
        "formula": formula_text,
        "variables": state_vars,
        "domains": described,
        "forbidden_initial_states": forbidden,
        "valid_initial_states": initial,
        "unreachable_values": unreachable,
        "counts": {
            "configurations": len(configs), "forbidden_initial": len(forbidden), "valid_initial": len(initial),
            "cases": len(cases),
            "allowed": sum(c["outcome"] == "allowed" for c in cases),
            "not_allowed": sum(c["outcome"] == "not_allowed" for c in cases),
        },
        "cases": cases,
    }


def property_files(home: str, directory: Path) -> list[Path]:
    """File di property la cui meta.home è la casa richiesta."""
    found = []
    for path in sorted(directory.glob("*.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8")).get("meta", {})
        except json.JSONDecodeError:
            continue
        if meta.get("home") == home:
            found.append(path)
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--homes", type=Path, default=DEFAULT_HOMES, help="file JSON delle case")
    ap.add_argument("--home", required=True, help="id della casa (es. home_1)")
    ap.add_argument("--properties", type=Path, nargs="*",
                    help="file di property; default: tutti quelli della casa in results/properties")
    ap.add_argument("--properties-dir", type=Path, default=PROPERTIES_DIR)
    ap.add_argument("--formula", help="enumera questa sola formula e stampa il JSON, senza salvare")
    ap.add_argument("--max-changes", type=int, default=None,
                    help="numero massimo di variabili cambiate da un'azione (default: tutte quelle della formula)")
    ap.add_argument("--seed", type=int, default=42, help="seme per gli stati casuali degli altri device e gli orari")
    ap.add_argument("--out-dir", type=Path, default=CASES_DIR)
    ap.add_argument("--force", action="store_true", help="rigenera anche se il file di output esiste")
    args = ap.parse_args()

    homes = load_homes(args.homes)
    if args.home not in homes:
        print(f"casa {args.home!r} non trovata; disponibili: {', '.join(homes)}", file=sys.stderr)
        return 2
    house = homes[args.home]

    if args.formula:
        result = enumerate_property("FORMULA", args.formula, house, args.max_changes, args.seed)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    files = args.properties or property_files(args.home, args.properties_dir)
    if not files:
        print(f"nessun file di property per {args.home} in {args.properties_dir}", file=sys.stderr)
        return 2
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for path in files:
        out_path = args.out_dir / path.name
        if out_path.exists() and not args.force:
            print(f"esiste già, salto: {out_path}")
            continue
        parsed = json.loads(path.read_text(encoding="utf-8")).get("parsed")
        if not parsed:
            print(f"{path.name}: nessun JSON di property (campo parsed vuoto), salto")
            continue
        record: dict[str, Any] = {
            "meta": {"home": args.home, "homes_file": str(args.homes), "properties_file": str(path),
                     "max_changes": args.max_changes, "seed": args.seed},
            "properties": [],
            "errors": {},
            "cases": [],
        }
        for cat in parsed.get("categories", []):
            for prop in cat.get("properties", []):
                pid = prop.get("id", "?")
                try:
                    result = enumerate_property(pid, prop["formula"], house, args.max_changes, args.seed)
                except (ValueError, KeyError) as e:
                    record["errors"][pid] = str(e)
                    print(f"  [ERR] {pid}: {e}")
                    continue
                info = {"category": cat.get("category"), "property_text": prop.get("natural_language")}
                for case in result.pop("cases"):
                    record["cases"].append({"case_id": case.pop("case_id"), **info, **case})
                record["properties"].append({**info, **result})
                c = result["counts"]
                print(f"  {pid}: {c['valid_initial']} stati iniziali validi ({c['forbidden_initial']} vietati), "
                      f"{c['cases']} casi: {c['allowed']} allowed, {c['not_allowed']} not_allowed")
        out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"salvato {out_path}: {len(record['cases'])} casi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
