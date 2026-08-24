"""
generate_messages.py — Genera mensajes de venta con IA para los leads ya en la DB.

Úsalo después de un run con --no-ai para añadir los mensajes sin re-scrapear.

Uso:
    python generate_messages.py          # top 100 leads por score
    python generate_messages.py --top 50
    python generate_messages.py --output mi_csv.csv
"""

import argparse
import csv
import io
import json
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from dotenv import load_dotenv
load_dotenv()

from database import fetch_top_leads_v2, update_lead_mockup_and_message
from message_generator import MessageGenerator

_CSV_HEADERS = [
    "Ranking",
    "Score de Conversión",
    "Nombre del Negocio",
    "Teléfono",
    "Dirección Completa",
    "Calificación (★)",
    "Total Reseñas",
    "Verificado",
    "Categoría",
    "Ruta Mockup Web",
    "Mensaje de Ventas",
]


def run(top: int, output: str, force: bool = False) -> None:
    print()
    print("=" * 60)
    print("  Generación de mensajes de venta con IA")
    print(f"  Modelo  : claude-haiku-4-5-20251001")
    print(f"  Leads   : top {top} por score de conversión")
    print(f"  Salida  : {output}")
    print("=" * 60)
    print()

    rows = fetch_top_leads_v2(limit=top)
    if not rows:
        print("[!] No hay leads en la DB. Corre main_v2.py primero.")
        return

    print(f"[OK] {len(rows)} leads cargados desde la DB.\n")

    generator = MessageGenerator()
    csv_rows = []

    for rank, row in enumerate(rows, 1):
        name = row["business_name"] or "el negocio"
        mockup = row["mockup_path"] or ""
        existing_msg = row["sales_message"] or ""

        print(f"  [{rank:>3}/{len(rows)}] {name[:50]:<50}", end=" ", flush=True)

        # Reutilizar mensaje existente (salvo que --force esté activo o sea fallback genérico)
        is_fallback = existing_msg.startswith("Hola, somos una agencia de diseño web")
        if existing_msg and len(existing_msg) > 50 and not force and not is_fallback:
            print("(ya tiene mensaje ✓)")
            msg = existing_msg
        else:
            lead = {
                "place_id":      row["place_id"],
                "business_name": name,
                "phone":         row["phone"],
                "address":       row["address"],
                "category":      row["category"],
                "rating":        row["rating"],
                "user_ratings":  row["user_ratings"],
            }
            msg = generator.generate(lead, mockup)
            update_lead_mockup_and_message(row["place_id"], mockup, msg)
            print("✓")

        csv_rows.append({
            "Ranking":              rank,
            "Score de Conversión":  row["score"],
            "Nombre del Negocio":   name,
            "Teléfono":             row["phone"] or "",
            "Dirección Completa":   row["address"] or "",
            "Calificación (★)":     row["rating"] or "",
            "Total Reseñas":        row["user_ratings"] or 0,
            "Verificado":           "Sí" if row["verified"] else "No",
            "Categoría":            row["category"] or "",
            "Ruta Mockup Web":      mockup,
            "Mensaje de Ventas":    msg,
        })

    # Export
    try:
        with open(output, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=_CSV_HEADERS)
            writer.writeheader()
            writer.writerows(csv_rows)
        print(f"\n[OK] CSV exportado → '{output}'")
    except PermissionError:
        fallback = output.replace(".csv", "_new.csv")
        with open(fallback, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=_CSV_HEADERS)
            writer.writeheader()
            writer.writerows(csv_rows)
        print(f"\n[OK] CSV exportado → '{fallback}' (archivo anterior en uso)")

    print(f"\n{'=' * 60}")
    print(f"  Listo. {len(csv_rows)} leads con mensaje de venta.")
    print(f"{'=' * 60}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera mensajes de venta con IA para los leads ya en la DB."
    )
    parser.add_argument("--top", type=int, default=100,
                        help="Cuántos leads procesar (default: 100)")
    parser.add_argument("--output", default="leads_alta_conversion.csv",
                        help="CSV de salida (default: leads_alta_conversion.csv)")
    parser.add_argument("--force", action="store_true",
                        help="Regenerar todos los mensajes aunque ya existan")
    args = parser.parse_args()
    run(top=args.top, output=args.output, force=args.force)


if __name__ == "__main__":
    main()
