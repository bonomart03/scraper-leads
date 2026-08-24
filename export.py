"""
export.py — Exports all stored leads to a UTF-8 CSV file.
"""

import csv
from database import fetch_all_leads

_HEADERS = [
    "Nombre",
    "Teléfono",
    "Dirección",
    "Categoría",
    "Rating",
    "Nº Reseñas",
    "Búsqueda",
    "Ubicación",
    "Fecha captura",
]


def export_csv(output_path: str = "leads_export.csv") -> int:
    rows = fetch_all_leads()
    if not rows:
        print("[INFO] No hay leads almacenados para exportar.")
        return 0

    try:
        with open(output_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(_HEADERS)
            for row in rows:
                writer.writerow(list(row))
        print(f"[OK] {len(rows)} leads exportados -> '{output_path}'")
    except PermissionError:
        fallback = output_path.replace(".csv", "_nuevo.csv")
        with open(fallback, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(_HEADERS)
            for row in rows:
                writer.writerow(list(row))
        print(f"[OK] {len(rows)} leads exportados -> '{fallback}' (archivo anterior estaba abierto)")
    return len(rows)
