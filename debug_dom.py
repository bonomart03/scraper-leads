"""
Script de diagnóstico: abre un negocio en Google Maps,
toma screenshot y vuelca el HTML del panel de detalles.
"""
from playwright.sync_api import sync_playwright
import time, pathlib

URL = "https://www.google.com/maps/search/peluquerias+Cordoba+Argentina"

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=False)
    ctx = browser.new_context(locale="es-ES", viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.goto(URL, wait_until="domcontentloaded")
    time.sleep(3)

    # Aceptar cookies si aparece
    for label in ["Aceptar todo", "Accept all"]:
        try:
            btn = page.get_by_role("button", name=label)
            if btn.is_visible(timeout=2000):
                btn.click()
                time.sleep(1)
        except:
            pass

    # Click primer resultado
    card = page.locator("a.hfpxzc").first
    card.click()
    time.sleep(4)

    # Screenshot
    page.screenshot(path="debug_screenshot.png", full_page=False)
    print("Screenshot guardado: debug_screenshot.png")

    # Volcar HTML del panel lateral
    panel_html = page.locator("div[role='main']").first.inner_html()
    pathlib.Path("debug_panel.html").write_text(panel_html, encoding="utf-8")
    print("HTML guardado: debug_panel.html")

    # Intentar los selectores actuales y reportar
    tests = {
        "tel: href"             : "a[href^='tel:']",
        "data-item-id phone"    : "[data-item-id^='phone:tel:']",
        "data-item-id address"  : "button[data-item-id='address']",
        "aria-label direccion"  : "button[aria-label*='irección']",
        "Io6YTe"                : ".Io6YTe",
        "category DkEaL"        : "button.DkEaL",
        "fontBodyMedium"        : ".fontBodyMedium",
        "website authority"     : "a[data-item-id='authority']",
        "h1 name"               : "h1",
    }
    print("\n--- Resultados de selectores ---")
    for label, sel in tests.items():
        try:
            els = page.locator(sel).all()
            texts = [e.inner_text()[:60] for e in els[:3] if e.is_visible()]
            print(f"  {label:<30} ({len(els)} elementos): {texts}")
        except Exception as ex:
            print(f"  {label:<30} ERROR: {ex}")

    browser.close()
