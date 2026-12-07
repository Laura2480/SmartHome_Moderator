"""Controlli automatici sulle proprietà generate (output JSON del prompt).

Verifica, per ogni proprietà: grammatica della formula, grounding (stanza, device, attributo e valore
esistono nella casa), almeno due device distinti, complessità dichiarata = variabili distinte
(+1 se c'è TIME_IN), operatori d'ordine solo su attributi numerici. Non verifica consistenza
tra proprietà né fedeltà del testo: quelle restano alla revisione umana (e a un solver, più avanti).
"""
from __future__ import annotations

import re
from typing import Any

STATE_ATOM = re.compile(r'([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\s*(==|!=|<=|>=|<|>)\s*("[^"]*"|-?\d+)')
TIME_ATOM = re.compile(r'TIME_IN\(\s*"(\d{2}):(\d{2})"\s*,\s*"(\d{2}):(\d{2})"\s*\)')
TOKEN = re.compile(r'\s*(AND|OR|NOT|\(|\))\s*')


def parse_formula(formula: str) -> dict[str, Any]:
    """Estrae atomi di stato e di tempo; controlla che il resto siano solo AND/OR/NOT e parentesi."""
    atoms = []
    rest = formula
    for m in STATE_ATOM.finditer(formula):
        room, device, attr, op, val = m.groups()
        value = val[1:-1] if val.startswith('"') else int(val)
        atoms.append({"room": room, "device": device, "attr": attr, "op": op, "value": value, "quoted": val.startswith('"')})
    rest = STATE_ATOM.sub(" ", rest)
    times = [m.groups() for m in TIME_ATOM.finditer(rest)]
    rest = TIME_ATOM.sub(" ", rest)
    leftover = TOKEN.sub(" ", rest).strip()
    if leftover:
        raise ValueError(f"token non ammessi nella formula: {leftover!r}")
    if not atoms and not times:
        raise ValueError("formula senza atomi")
    depth = 0
    for ch in formula:
        depth += ch == "("
        depth -= ch == ")"
        if depth < 0:
            raise ValueError("parentesi sbilanciate")
    if depth != 0:
        raise ValueError("parentesi sbilanciate")
    return {"atoms": atoms, "times": times}


def check_property(prop: dict[str, Any], index: dict[tuple[str, str, str], dict[str, Any]]) -> list[str]:
    """Ritorna la lista degli errori (vuota se la proprietà passa i controlli automatici)."""
    errors: list[str] = []
    try:
        parsed = parse_formula(prop["formula"])
    except ValueError as e:
        return [f"grammatica: {e}"]
    variables: set[tuple[str, str, str]] = set()
    devices: set[tuple[str, str]] = set()
    for a in parsed["atoms"]:
        key = (a["room"], a["device"], a["attr"])
        variables.add(key)
        devices.add((a["room"], a["device"]))
        spec = index.get(key)
        if spec is None:
            errors.append(f"grounding: {a['room']}.{a['device']}.{a['attr']} non esiste nella casa")
            continue
        if spec.get("type") == "enum":
            if a["op"] not in ("==", "!="):
                errors.append(f"operatore {a['op']} su attributo categorico {a['attr']}")
            if a["value"] not in spec["options"]:
                errors.append(f"valore {a['value']!r} non ammesso per {a['room']}.{a['device']}.{a['attr']} (opzioni: {spec['options']})")
        elif spec.get("type") == "int":
            if a["quoted"]:
                errors.append(f"valore tra virgolette per attributo numerico {a['attr']}")
            else:
                lo, hi = int(spec["lowest"]), int(spec["highest"])
                if not lo <= a["value"] <= hi:
                    errors.append(f"valore {a['value']} fuori dal range {lo}..{hi} per {a['attr']}")
    for h1, m1, h2, m2 in parsed["times"]:
        if not (0 <= int(h1) < 24 and 0 <= int(m1) < 60 and 0 <= int(h2) < 24 and 0 <= int(m2) < 60):
            errors.append("orario non valido in TIME_IN")
    if len(devices) < 2:
        errors.append(f"solo {len(devices)} device distinto/i (ne servono almeno 2)")
    complexity = len(variables) + (1 if parsed["times"] else 0)
    if prop.get("complexity") != complexity:
        errors.append(f"complessità dichiarata {prop.get('complexity')} ma calcolata {complexity}")
    return errors


def validate_output(result: dict[str, Any], index: dict[tuple[str, str, str], dict[str, Any]]) -> dict[str, list[str]]:
    """Mappa id proprietà -> errori, per tutte le categorie dell'output."""
    report: dict[str, list[str]] = {}
    for cat in result.get("categories", []):
        for prop in cat.get("properties", []):
            report[prop.get("id", "?")] = check_property(prop, index)
    return report
