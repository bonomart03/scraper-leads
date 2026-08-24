"""
main_v2.py — Full pipeline: scrape → score → top-100 → mockups → AI messages → CSV.

Usage:
    python main_v2.py "restaurantes" "Madrid, España"
    python main_v2.py "peluquerías" "Barcelona, España" --max 200 --headless
    python main_v2.py "gimnasios" "Sevilla, España" --max 150 --top 50

Options:
    --max     How many businesses to scrape (must be > --top to have enough without-web
              candidates after filtering). Default: 150
    --top     How many leads to include in the final CSV (default: 100)
    --headless  Run browser in headless mode (no visible window)
    --no-ai   Skip AI message generation (useful if you have no API key yet)
    --output  CSV filename (default: leads_alta_conversion.csv)
"""

import argparse
import csv
import io
import json
import os
import sys

# Force UTF-8 on Windows terminals
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from dotenv import load_dotenv

load_dotenv()

from database import (
    init_db,
    upgrade_db,
    create_search,
    insert_lead_v2,
    update_search_stats,
    update_lead_mockup_path,
    update_lead_mockup_and_message,
    fetch_top_leads_v2,
    get_total_leads,
)
from filters import has_website, extract_lead
from mockup_generator import generate_mockup
from scorer import calculate_score
from scraper import search_and_scrape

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


# ─────────────────────────────────────────────────────────────────────────────

def _banner(query: str, location: str, max_results: int, top: int) -> None:
    print()
    print("=" * 65)
    print("  SCRAPPER 2.0  —  Lead Generator + Mockup + AI Sales Message")
    print(f"  Búsqueda : {query}")
    print(f"  Ubicación: {location}")
    print(f"  Analizar : {max_results} negocios  →  Top {top} leads sin web")
    print("=" * 65)
    print()


def _export_csv(rows: list[dict], output_path: str) -> None:
    try:
        _write_csv(rows, output_path)
    except PermissionError:
        fallback = output_path.replace(".csv", "_v2.csv")
        print(f"  [!] Archivo en uso — guardando como '{fallback}'")
        _write_csv(rows, fallback)


def _write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n  [OK] {len(rows)} leads exportados → '{path}'")


# ─────────────────────────────────────────────────────────────────────────────

def run(
    query: str,
    location: str,
    max_results: int,
    top: int,
    headless: bool,
    use_ai: bool,
    output: str,
) -> None:
    _banner(query, location, max_results, top)

    # ── DB init + migration ───────────────────────────────────────────────────
    init_db()
    upgrade_db()
    search_id = create_search(query, location, radius=0)

    # ── Phase 1: Scrape ───────────────────────────────────────────────────────
    print("[1/5] Abriendo navegador y scrapeando Google Maps...")
    raw_businesses = search_and_scrape(
        query=query,
        location=location,
        max_results=max_results,
        headless=headless,
    )
    total_found = len(raw_businesses)
    print(f"\n[2/5] {total_found} negocios obtenidos. Filtrando y puntuando...\n")

    # ── Phase 2: Filter + Score + DB insert ───────────────────────────────────
    leads_scored: list[dict] = []
    total_leads_inserted = 0

    for biz in raw_businesses:
        name_display = (biz.get("business_name") or "?")[:45]
        prefix = f"  {name_display:<45}"

        if has_website(biz):
            print(f"{prefix} >> DESCARTADO (tiene web)")
            continue

        lead = extract_lead(biz.get("place_id", ""), biz)
        if lead is None:
            continue

        # Attach v2 fields
        lead["reviews"] = biz.get("reviews") or []
        lead["verified"] = biz.get("verified", False)
        lead["score"] = calculate_score(
            rating=lead.get("rating"),
            user_ratings=lead.get("user_ratings"),
            verified=lead["verified"],
        )

        inserted = insert_lead_v2(lead, search_id)
        stars = f"{lead['rating']:.1f}★" if lead.get("rating") else "  —★"
        reviews_n = lead.get("user_ratings") or 0
        score_str = f"score={lead['score']:.1f}"

        if inserted:
            total_leads_inserted += 1
            print(f"{prefix} >> {stars} {reviews_n:>4} reseñas | {score_str}")
        else:
            print(f"{prefix} >> ya en DB | {score_str}")

        leads_scored.append(lead)

    update_search_stats(search_id, total_found, len(leads_scored))

    if not leads_scored:
        print("\n  [!] No se encontraron leads sin web. Prueba aumentar --max.\n")
        return

    # ── Phase 3: Select top N by score ───────────────────────────────────────
    leads_scored.sort(key=lambda x: x["score"], reverse=True)
    top_leads = leads_scored[:top]

    print(f"\n[3/5] Top {len(top_leads)} leads seleccionados por score de conversión.")
    print(f"      Score más alto: {top_leads[0]['score']:.1f}  |  "
          f"Score más bajo: {top_leads[-1]['score']:.1f}")

    # ── Phase 4: Generate mockups ─────────────────────────────────────────────
    print(f"\n[4/5] Generando mockups HTML en /mockups/ ...")
    for i, lead in enumerate(top_leads, 1):
        name = lead.get("business_name", "negocio")
        try:
            mockup_path = generate_mockup(lead, output_dir="mockups")
            lead["mockup_path"] = mockup_path
            update_lead_mockup_path(lead["place_id"], mockup_path)
            print(f"  [{i:>3}/{len(top_leads)}] {name[:45]:<45} → {mockup_path}")
        except Exception as exc:
            lead["mockup_path"] = ""
            print(f"  [{i:>3}/{len(top_leads)}] {name[:45]:<45} >> ERROR: {exc}")

    # ── Phase 5: Generate AI sales messages ───────────────────────────────────
    if use_ai:
        print(f"\n[5/5] Generando mensajes de venta con IA ({len(top_leads)} leads)...")
        try:
            from message_generator import MessageGenerator
            generator = MessageGenerator()
            for i, lead in enumerate(top_leads, 1):
                name = lead.get("business_name", "negocio")
                mockup_path = lead.get("mockup_path", "")
                print(f"  [{i:>3}/{len(top_leads)}] {name[:50]:<50}", end=" ", flush=True)
                try:
                    msg = generator.generate(lead, mockup_path)
                    lead["sales_message"] = msg
                    update_lead_mockup_and_message(
                        lead["place_id"],
                        mockup_path,
                        msg,
                    )
                    print("✓")
                except Exception as exc:
                    lead["sales_message"] = ""
                    print(f">> ERROR: {exc}")
        except ValueError as exc:
            print(f"  [!] No se pudo inicializar el generador de IA: {exc}")
            print("  [!] Exportando sin mensajes de venta. "
                  "Añade ANTHROPIC_API_KEY al .env y reintenta.")
            for lead in top_leads:
                lead.setdefault("sales_message", "")
    else:
        print("\n[5/5] Omitiendo generación de IA (--no-ai activo).")
        for lead in top_leads:
            lead.setdefault("sales_message", "")

    # ── Export CSV ────────────────────────────────────────────────────────────
    print(f"\n{'=' * 65}")
    print("  Exportando CSV final...")

    csv_rows = []
    for rank, lead in enumerate(top_leads, 1):
        csv_rows.append({
            "Ranking":              rank,
            "Score de Conversión":  lead.get("score", 0),
            "Nombre del Negocio":   lead.get("business_name", ""),
            "Teléfono":             lead.get("phone") or "",
            "Dirección Completa":   lead.get("address") or "",
            "Calificación (★)":     lead.get("rating") or "",
            "Total Reseñas":        lead.get("user_ratings") or 0,
            "Verificado":           "Sí" if lead.get("verified") else "No",
            "Categoría":            lead.get("category") or "",
            "Ruta Mockup Web":      lead.get("mockup_path") or "",
            "Mensaje de Ventas":    lead.get("sales_message") or "",
        })

    _export_csv(csv_rows, output)

    print()
    print("  Resumen final:")
    print(f"  ├─ Negocios analizados    : {total_found}")
    print(f"  ├─ Leads sin web          : {len(leads_scored)}")
    print(f"  ├─ Top leads exportados   : {len(top_leads)}")
    print(f"  ├─ Mockups generados      : mockups/")
    print(f"  └─ CSV generado           : {output}")
    print(f"{'=' * 65}\n")


# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="SCRAPPER 2.0 — Genera los 100 mejores leads sin web con mockup + mensaje IA.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python main_v2.py "restaurantes" "Madrid, España"
  python main_v2.py "peluquerías" "Barcelona, España" --max 200 --headless
  python main_v2.py "gimnasios" "Valencia, España" --top 50 --no-ai
        """,
    )
    parser.add_argument("query",    help="Qué buscar (ej: restaurantes)")
    parser.add_argument("location", help="Dónde buscar (ej: Madrid, España)")
    parser.add_argument(
        "--max", dest="max_results", type=int, default=150,
        help="Negocios a analizar antes de filtrar (default: 150)",
    )
    parser.add_argument(
        "--top", type=int, default=100,
        help="Cuántos leads incluir en el CSV final (default: 100)",
    )
    parser.add_argument(
        "--headless", action="store_true",
        help="Navegador sin ventana visible",
    )
    parser.add_argument(
        "--no-ai", dest="no_ai", action="store_true",
        help="Omitir la generación de mensajes con IA",
    )
    parser.add_argument(
        "--output", default="leads_alta_conversion.csv",
        help="Nombre del CSV de salida (default: leads_alta_conversion.csv)",
    )

    args = parser.parse_args()
    run(
        query=args.query,
        location=args.location,
        max_results=args.max_results,
        top=args.top,
        headless=args.headless,
        use_ai=not args.no_ai,
        output=args.output,
    )


if __name__ == "__main__":
    main()
