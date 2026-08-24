"""
main.py — CLI entry point and orchestration loop (Playwright edition).

Usage:
    python main.py "restaurantes" "Malaga, Espana"
    python main.py "pelucherias" "Madrid, Espana" --max 30 --headless
    python main.py --export
    python main.py --export --output clientes.csv
"""

import argparse
import sys
import io

# Force UTF-8 output so special characters print correctly on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from database import init_db, create_search, insert_lead, update_search_stats, get_total_leads
from export import export_csv
from filters import extract_lead, has_website
from scraper import search_and_scrape


def _banner(query: str, location: str, max_results: int) -> None:
    print()
    print("=" * 60)
    print("  Google Maps -- Generador de Leads (Playwright)")
    print(f"  Busqueda : {query}")
    print(f"  Ubicacion: {location}")
    print(f"  Max.     : {max_results} negocios")
    print("=" * 60)
    print()


def run_scrape(query: str, location: str, max_results: int, headless: bool) -> None:
    _banner(query, location, max_results)
    init_db()
    search_id = create_search(query, location, radius=0)

    print("[1/3] Abriendo navegador y buscando en Google Maps...")
    raw_businesses = search_and_scrape(
        query=query,
        location=location,
        max_results=max_results,
        headless=headless,
    )
    total_found = len(raw_businesses)
    print(f"\n[2/3] {total_found} negocios obtenidos. Filtrando y guardando...\n")

    total_leads = 0

    for business in raw_businesses:
        name = business.get("business_name", "?")
        place_id = business.get("place_id", "")
        prefix = f"  {name[:45]:<45}"

        if has_website(business):
            print(f"{prefix} >> DESCARTADO (tiene web)")
            continue

        lead = extract_lead(place_id, business)
        if lead is None:
            continue

        inserted = insert_lead(lead, search_id)
        phone_str = lead.get("phone") or "sin telefono"

        if inserted:
            total_leads += 1
            print(f"{prefix} >> LEAD NUEVO [OK] | {phone_str}")
        else:
            print(f"{prefix} >> ya en DB")

    update_search_stats(search_id, total_found, total_leads)

    print()
    print("=" * 60)
    print("[3/3] Resumen")
    print(f"  Analizados            : {total_found}")
    print(f"  Leads nuevos (sin web): {total_leads}")
    print(f"  Total acumulado en DB : {get_total_leads()}")
    print("=" * 60)
    print()

    if total_leads > 0:
        default_csv = "leads_export.csv"
        export_csv(default_csv)
        print(f"  CSV guardado en: {default_csv}")


def run_export(output: str) -> None:
    init_db()
    export_csv(output)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera leads de Google Maps -- negocios fisicos sin pagina web.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python main.py "restaurantes" "Sevilla, Espana"
  python main.py "gimnasios" "Buenos Aires, Argentina" --max 40 --headless
  python main.py --export --output prospectos.csv
        """,
    )
    parser.add_argument("query", nargs="?", help="Que buscar (ej: pelucherias)")
    parser.add_argument("location", nargs="?", help="Donde buscar (ej: Valencia, Espana)")
    parser.add_argument("--max", dest="max_results", type=int, default=20,
                        help="Maximo de negocios a analizar (default: 20)")
    parser.add_argument("--headless", action="store_true",
                        help="Ejecutar navegador en segundo plano (sin ventana)")
    parser.add_argument("--export", action="store_true",
                        help="Exportar todos los leads a CSV y salir")
    parser.add_argument("--output", default="leads_export.csv", metavar="ARCHIVO",
                        help="Nombre del CSV de exportacion (default: leads_export.csv)")

    args = parser.parse_args()

    if args.export:
        run_export(args.output)
        return

    if not args.query or not args.location:
        parser.error("Debes indicar <query> y <location>, o usar --export.")

    run_scrape(args.query, args.location, args.max_results, args.headless)


if __name__ == "__main__":
    main()
