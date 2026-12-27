"""Run offline baselines and optionally compare locally installed Ollama models."""
import argparse
import json
from dataclasses import asdict
from functools import partial
from http.client import HTTPException

from evaluate_orders import commitment_rule, evaluate, last_number, load_cases, metrics, ollama


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", default=[], help="Installed Ollama name. Repeat to compare.")
    parser.add_argument("--json", action="store_true", help="Write machine-readable results to stdout.")
    parser.add_argument("--failures", action="store_true", help="Print missed cases below each score.")
    args = parser.parse_args()
    readers = {"last-number": last_number, "commitment-rule": commitment_rule}
    for model in args.model:
        readers["ollama/" + model] = partial(ollama, model=model)
    cases = load_cases()
    report = {}
    for name, reader in readers.items():
        try:
            rows = [evaluate(case, reader) for case in cases]
        except (OSError, HTTPException, RuntimeError) as exc:
            parser.exit(2, f"{name}: {exc}. Check your local Ollama server and installed model.\n")
        scores = metrics(rows)
        report[name] = {"metrics": scores, "cases": [dict(asdict(r), correct=r.correct) for r in rows]}
        if args.json:
            continue
        print(f"{name:20} " + ("exact {exact}/{cases} | shortages {shortages_found}/{shortages} | "
                               "false alarms {false_shortages} | invalid {invalid}").format(**scores))
        if args.failures:
            for row in rows:
                if not row.correct:
                    print(f"  {row.id}: expected {row.expected}, got {row.quantity} "
                          f"({row.action}) {row.error or ascii(row.quote)}")
    if args.json:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
