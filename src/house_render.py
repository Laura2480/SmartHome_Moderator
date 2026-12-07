"""Carica le case di data/homes/*.json e le rende come testo per {{HOUSE_DESCRIPTION}}.

Formato della casa (output di generator/home_devices.py):
  {"home_1": {"<room>": [{"device": ..., "states": [...], "attributes": {...}, "operations": {...}}, ...]}}
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HOMES = ROOT / "data" / "homes" / "Home_devices.json"


def load_homes(path: Path = DEFAULT_HOMES) -> dict[str, dict[str, list[dict[str, Any]]]]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _attr_line(name: str, spec: dict[str, Any]) -> str:
    kind = spec.get("type")
    if kind == "int":
        return f"      attribute {name}: int, range {spec['lowest']}..{spec['highest']}"
    if kind == "enum":
        return f"      attribute {name}: enum, options " + ", ".join(f'"{o}"' for o in spec["options"])
    return f"      attribute {name}: {kind}"


def _op_sig(name: str, params: dict[str, str]) -> str:
    inner = ", ".join(f"{p}: {t}" for p, t in params.items())
    return f"{name}({inner})"


def render_house(home_id: str, house: dict[str, list[dict[str, Any]]]) -> str:
    """Testo leggibile: ogni stanza, ogni device con stati, attributi (tipo e valori ammessi) e metodi.

    Tutti gli attributi sono attuatori (modificabili con un metodo); non ci sono sensori in queste case.
    L'attributo `state` esiste per ogni device e vale uno dei valori in `states`.
    """
    lines = [f"house_id: {home_id}", "All devices below are actuators: every attribute, including state, can be changed by the listed methods. There are no sensors.", ""]
    for room, devices in house.items():
        lines.append(f"room: {room}")
        for d in devices:
            lines.append(f"    device: {d['device']}")
            lines.append("      attribute state: enum, options " + ", ".join(f'"{s}"' for s in d["states"]))
            for a_name, a_spec in d["attributes"].items():
                lines.append(_attr_line(a_name, a_spec))
            lines.append("      methods: " + ", ".join(_op_sig(n, p) for n, p in d["operations"].items()))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def house_index(house: dict[str, list[dict[str, Any]]]) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Mappa (room, device, attribute) -> spec, con `state` come attributo enum. Serve al validatore."""
    idx: dict[tuple[str, str, str], dict[str, Any]] = {}
    for room, devices in house.items():
        for d in devices:
            idx[(room, d["device"], "state")] = {"type": "enum", "options": list(d["states"])}
            for a_name, a_spec in d["attributes"].items():
                idx[(room, d["device"], a_name)] = a_spec
    return idx


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Stampa una casa nel formato usato nel prompt.")
    ap.add_argument("--homes", type=Path, default=DEFAULT_HOMES)
    ap.add_argument("--home", default="home_1")
    args = ap.parse_args()
    homes = load_homes(args.homes)
    print(render_house(args.home, homes[args.home]))
