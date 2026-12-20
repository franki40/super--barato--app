#!/usr/bin/env python3
"""Diagnóstico de datos abiertos de precios tuTándem (licencia CC BY 4.0)."""
import csv
import io
import json
import urllib.request
from collections import Counter, defaultdict
from datetime import date

URL = "https://tutandem.es/datos/cesta-diaria.csv"
ATTRIBUTION = "tuTándem, precios del súper — https://tutandem.es/datos"

def main():
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "SuperBarato/0.1 (open-price-source-evaluation)", "Accept": "text/csv"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read().decode("utf-8-sig")
        headers = dict(response.headers)
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows:
        raise RuntimeError("El CSV no contiene filas.")
    required = {"fecha", "producto", "nombre", "grupo", "unidad", "cadena", "precio_por_unidad_eur"}
    missing = required - set(rows[0])
    if missing:
        raise RuntimeError(f"Faltan columnas: {sorted(missing)}")

    valid = []
    for row in rows:
        try:
            price = float(row["precio_por_unidad_eur"].replace(",", "."))
            parsed = date.fromisoformat(row["fecha"][:10])
        except (ValueError, AttributeError):
            continue
        if price > 0:
            valid.append({**row, "_price": price, "_date": parsed})

    latest_by_store = defaultdict(list)
    counts = Counter()
    latest_dates = {}
    for row in valid:
        store = row["cadena"].strip()
        counts[store] += 1
        if store not in latest_dates or row["_date"] > latest_dates[store]:
            latest_dates[store] = row["_date"]
    for store, latest in latest_dates.items():
        latest_by_store[store] = [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in valid if row["cadena"].strip() == store and row["_date"] == latest
        ]

    dia = latest_by_store.get("Dia", []) or latest_by_store.get("DIA", [])
    result = {
        "source": URL,
        "attribution": ATTRIBUTION,
        "csv_last_modified": headers.get("Last-Modified"),
        "rows_total": len(rows),
        "rows_valid": len(valid),
        "stores": {
            store: {"rows": counts[store], "latest_date": latest.isoformat(),
                    "latest_rows": latest_by_store[store]}
            for store, latest in sorted(latest_dates.items())
        },
        "dia_latest_rows": dia,
        "limitations": [
            "26 basic categories/products only, not a full supermarket catalogue",
            "price is median per kg/litre/unit across equivalent references, not a specific SKU",
            "not store- or postal-code-specific; excludes loyalty-card discounts",
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    with open("tutandem-open-prices-results.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    if not dia:
        raise RuntimeError("No hay filas recientes de DIA en el CSV.")
    if max(latest_dates.values()).toordinal() < date.today().toordinal() - 3:
        raise RuntimeError("Los datos del CSV están demasiado desactualizados.")

if __name__ == "__main__":
    main()
