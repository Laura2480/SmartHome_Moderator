"""Genera le moderator properties di una casa con Claude, usando prompts/generate_properties.md.

Esempio (una casa, al massimo una proprietà per livello, complessità fino a 2):
    python src/generate_properties.py --home home_1 --max-complexity 2 --max-per-level 1

Chiave API: letta da --key-file (JSON con "anthropic_api_key"), altrimenti dall'ambiente
(ANTHROPIC_API_KEY). La chiave non viene mai stampata né salvata nei risultati.
Ogni esecuzione salva un file in results/properties/ e, se il file esiste già, salta (salvo --force).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

for _stream in (sys.stdout, sys.stderr):  # console Windows in cp1252: il prompt contiene caratteri Unicode
    _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from house_render import DEFAULT_HOMES, house_index, load_homes, render_house  # noqa: E402
from validate_properties import validate_output  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / "prompts" / "generate_properties.md"
DEFAULT_KEY_FILE = Path(r"C:\Users\ldesa\PycharmProjects\PhD_Report\crawler\config_v2.json")
RESULTS_DIR = ROOT / "results" / "properties"


def fill_prompt(house_text: str, max_complexity: int, max_per_level: int) -> str:
    template = PROMPT_PATH.read_text(encoding="utf-8")
    for placeholder in ("{{HOUSE_DESCRIPTION}}", "{{MAX_COMPLEXITY}}", "{{MAX_PER_LEVEL}}"):
        if placeholder not in template:
            raise ValueError(f"placeholder {placeholder} assente nel prompt")
    return (template.replace("{{HOUSE_DESCRIPTION}}", house_text.rstrip())
                    .replace("{{MAX_COMPLEXITY}}", str(max_complexity))
                    .replace("{{MAX_PER_LEVEL}}", str(max_per_level)))


def read_api_key(key_file: Path | None) -> str | None:
    if key_file and key_file.exists():
        try:
            data = json.loads(key_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        key = data.get("anthropic_api_key")
        if key:
            return key
    return None


def extract_json(text: str) -> dict[str, Any]:
    """Il prompt chiede JSON puro; tollera comunque eventuali code fence o testo attorno."""
    s = text.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        s = s.rsplit("```", 1)[0]
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("nessun oggetto JSON nella risposta")
    return json.loads(s[start:end + 1])


def call_claude(prompt: str, model: str, effort: str, max_tokens: int, api_key: str | None,
                fallback: bool) -> tuple[Any, float]:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    kwargs: dict[str, Any] = dict(
        model=model,
        max_tokens=max_tokens,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    )
    t0 = time.time()
    if fallback:
        # Fallback server-side: su un rifiuto di policy la richiesta viene rieseguita su un altro modello.
        # response.model dice quale modello ha risposto davvero; viene salvato nei metadati.
        with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                         **kwargs) as stream:
            response = stream.get_final_message()
    else:
        with client.messages.stream(**kwargs) as stream:
            response = stream.get_final_message()
    return response, time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--homes", type=Path, default=DEFAULT_HOMES, help="file JSON delle case")
    ap.add_argument("--home", default="home_1", help="id della casa (es. home_1)")
    ap.add_argument("--max-complexity", type=int, default=2)
    ap.add_argument("--max-per-level", type=int, default=1)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-tokens", type=int, default=64000)
    ap.add_argument("--key-file", type=Path, default=DEFAULT_KEY_FILE,
                    help='JSON con "anthropic_api_key"; se manca si usa ANTHROPIC_API_KEY')
    ap.add_argument("--no-fallback", action="store_true", help="disattiva il fallback server-side sui rifiuti")
    ap.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    ap.add_argument("--force", action="store_true", help="rigenera anche se il file di output esiste")
    ap.add_argument("--dry-run", action="store_true", help="stampa il prompt riempito e non chiama l'API")
    args = ap.parse_args()

    homes = load_homes(args.homes)
    if args.home not in homes:
        print(f"casa {args.home!r} non trovata; disponibili: {', '.join(homes)}", file=sys.stderr)
        return 2
    house = homes[args.home]
    house_text = render_house(args.home, house)
    prompt = fill_prompt(house_text, args.max_complexity, args.max_per_level)

    if args.dry_run:
        print(prompt)
        print(f"\n[dry-run] {len(prompt)} caratteri, ~{len(prompt) // 4} token stimati", file=sys.stderr)
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / f"{args.home}_c{args.max_complexity}_n{args.max_per_level}_{args.model}.json"
    if out_path.exists() and not args.force:
        print(f"esiste già, salto: {out_path}")
        return 0

    api_key = read_api_key(args.key_file)
    print(f"chiave: {'da ' + args.key_file.name if api_key else 'dall ambiente (SDK)'}")
    print(f"chiamo {args.model} (effort {args.effort}) per {args.home}, max_complexity={args.max_complexity}, "
          f"max_per_level={args.max_per_level} ...")
    response, elapsed = call_claude(prompt, args.model, args.effort, args.max_tokens, api_key,
                                    fallback=not args.no_fallback)

    text = "".join(b.text for b in response.content if b.type == "text")
    record: dict[str, Any] = {
        "meta": {
            "home": args.home, "homes_file": str(args.homes), "prompt_file": str(PROMPT_PATH),
            "max_complexity": args.max_complexity, "max_per_level": args.max_per_level,
            "model_requested": args.model, "model_served": response.model, "effort": args.effort,
            "stop_reason": response.stop_reason,
            "stop_details": response.stop_details.model_dump() if getattr(response, "stop_details", None) else None,
            "usage": response.usage.model_dump(), "elapsed_s": round(elapsed, 1),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "raw_text": text,
        "parsed": None,
        "validation": None,
    }
    if response.stop_reason == "refusal":
        print("il modello ha rifiutato:", record["meta"]["stop_details"])
    elif response.stop_reason == "max_tokens":
        print("output troncato (max_tokens): alzare --max-tokens")
    else:
        try:
            parsed = extract_json(text)
            record["parsed"] = parsed
            record["validation"] = validate_output(parsed, house_index(house))
        except (ValueError, json.JSONDecodeError) as e:
            print("risposta non parsabile come JSON:", e)

    out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"salvato {out_path}  ({elapsed:.0f}s, input {response.usage.input_tokens} tok, "
          f"output {response.usage.output_tokens} tok, modello servito {response.model})")

    if record["parsed"]:
        n_ok = n_bad = 0
        for cat in record["parsed"].get("categories", []):
            for prop in cat.get("properties", []):
                errs = record["validation"].get(prop.get("id"), [])
                flag = "OK " if not errs else "ERR"
                n_ok += not errs
                n_bad += bool(errs)
                print(f"  [{flag}] {prop.get('id')} (c={prop.get('complexity')}): {prop.get('formula')}")
                print(f"         {prop.get('natural_language')}")
                for e in errs:
                    print(f"         -> {e}")
        print(f"proprietà valide ai controlli automatici: {n_ok}, con errori: {n_bad}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
