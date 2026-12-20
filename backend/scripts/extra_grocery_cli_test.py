#!/usr/bin/env python3
"""Pruebas aisladas de cadenas alternativas; no modifica scrapers ni producción."""
import json
import os
import subprocess

STORES = ("aldi", "masymas", "ametller", "bonpreu", "eroski")
QUERIES = (
    "leche entera",
    "huevos",
    "aceite de oliva",
    "arroz",
    "pasta",
    "yogur natural",
)

def main():
    env = os.environ.copy()
    env.setdefault("GROCERY_ALDI_REGION", "pen")
    summary = {}
    for store in STORES:
        summary[store] = {}
        for query in QUERIES:
            cmd = ["grocery", "--store", store, "search", query, "--limit", "8", "--json"]
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=50, env=env)
                stdout = result.stdout.strip()
                stderr = result.stderr.strip()
                try:
                    data = json.loads(stdout) if stdout else None
                except json.JSONDecodeError:
                    data = stdout[:6000]
                summary[store][query] = {
                    "exit_code": result.returncode,
                    "data": data,
                    "stderr": stderr[:1500],
                }
                print(json.dumps({"store": store, "query": query, **summary[store][query]}, ensure_ascii=False))
            except subprocess.TimeoutExpired:
                print(json.dumps({"store": store, "query": query, "error": "timeout"}, ensure_ascii=False))
    with open("extra-grocery-cli-results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
