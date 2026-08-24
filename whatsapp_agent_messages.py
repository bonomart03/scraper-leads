"""
whatsapp_agent_messages.py — Genera mensajes de venta para ofrecer un AGENTE DE WHATSAPP
(reserva de turnos 24/7, recordatorios anti no-show, FAQ automática) a cada barbería/peluquería
ya scrapeada.

A diferencia de message_generator.py (ángulo "no tenés web"), este script vende el agente
de WhatsApp como solución al dolor real del negocio: perder turnos por no contestar a tiempo.

Lee un CSV existente (salida de main_v2.py), genera un mensaje personalizado por fila usando
Groq (Llama 3.3 70B) y escribe un CSV nuevo con la columna añadida "Mensaje Agente WhatsApp".

Uso:
    python whatsapp_agent_messages.py
    python whatsapp_agent_messages.py --input leads_san_martin_peluquerias.csv
    python whatsapp_agent_messages.py --input entrada.csv --output salida.csv
"""

import argparse
import csv
import io
import os
import random
import sys
import time

# Force UTF-8 on Windows terminals
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from dotenv import load_dotenv

load_dotenv()

_GROQ_MODEL = "llama-3.3-70b-versatile"
_MAX_TOKENS = 420
_NEW_COLUMN = "Mensaje Agente WhatsApp"

# Columnas de entrada (coinciden con la salida de main_v2.py)
_COL_NAME     = "Nombre del Negocio"
_COL_PHONE    = "Teléfono"
_COL_ADDRESS  = "Dirección Completa"
_COL_RATING   = "Calificación (★)"
_COL_REVIEWS  = "Total Reseñas"
_COL_CATEGORY = "Categoría"

_PROMPT_TEMPLATE = """\
Eres un vendedor experto de una agencia que instala AGENTES DE INTELIGENCIA ARTIFICIAL para WhatsApp en negocios locales.

Tu producto: un agente de WhatsApp que atiende solo, 24/7, a los clientes del negocio. Hace esto:
- Responde al instante cada mensaje (incluso cuando el dueño está trabajando con las manos ocupadas)
- Agenda turnos automáticamente
- Envía recordatorios para reducir los turnos que se pierden por inasistencia (no-shows)
- Responde precios, horarios y ubicación sin que nadie tenga que escribir

Redacta un mensaje de PRIMER CONTACTO en ESPAÑOL RIOPLATENSE (voseo argentino) para enviar por WhatsApp a este negocio:

• Nombre del negocio: {name}
• Tipo: {category}
• Reputación en Google Maps: {rating} estrellas con {reviews} reseñas

El mensaje DEBE:
1. Saludar por el nombre del negocio, cálido y breve (usar voseo: "tenés", "podés", "te escribo")
2. Mencionar de forma específica su reputación (las {rating} estrellas y {reviews} reseñas) como prueba de que TIENEN demanda real
3. Plantear el dolor concreto SIN alarmar: cuando están atendiendo, los WhatsApp de clientes quedan sin responder y esos turnos se pierden
4. Presentar el agente de WhatsApp como la solución: atiende y agenda turnos solo, 24/7, y manda recordatorios para que no falten
5. Proponer una DEMOSTRACIÓN EN VIVO: invitar a que escriban a un número de prueba para ver al agente en acción
6. Cerrar con una llamada a la acción simple y de baja fricción (ej: "¿Te muestro cómo funciona?")
7. Tono: cercano, de colega, NADA corporativo ni agresivo. Sin tecnicismos.
8. Extensión: entre 90 y 140 palabras. Podés usar 1 o 2 emojis, no más.

Escribe SOLO el mensaje listo para enviar por WhatsApp, sin asunto, sin títulos, sin explicaciones.\
"""


def _build_prompt(row: dict) -> str:
    name = (row.get(_COL_NAME) or "el negocio").strip()
    category = (row.get(_COL_CATEGORY) or "negocio local").strip()
    rating = (row.get(_COL_RATING) or "").strip() or "destacada"
    reviews = (row.get(_COL_REVIEWS) or "").strip() or "numerosas"
    return _PROMPT_TEMPLATE.format(name=name, category=category, rating=rating, reviews=reviews)


def _fallback(row: dict) -> str:
    name = (row.get(_COL_NAME) or "el negocio").strip()
    return (
        f"Hola equipo de {name}! 👋 Vi que tienen una reputación bárbara en Google. "
        f"Cuando están atendiendo, ¿quién contesta los WhatsApp de los clientes? Tenemos un "
        f"agente que responde y agenda turnos solo, 24/7, y manda recordatorios para que nadie "
        f"falte. ¿Te muestro cómo funciona con una demo en vivo?"
    )


class WhatsAppAgentGenerator:
    def __init__(self, delay_range=(1.2, 2.8)):
        self._delay_range = delay_range
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise ValueError("Falta GROQ_API_KEY en el .env.")
        from groq import Groq
        self._client = Groq(api_key=key)
        print(f"  [IA] Proveedor: Groq ({_GROQ_MODEL})")

    def generate(self, row: dict, retries: int = 3) -> str:
        prompt = _build_prompt(row)
        for attempt in range(1, retries + 1):
            try:
                resp = self._client.chat.completions.create(
                    model=_GROQ_MODEL,
                    max_tokens=_MAX_TOKENS,
                    messages=[{"role": "user", "content": prompt}],
                )
                msg = resp.choices[0].message.content.strip()
                time.sleep(random.uniform(*self._delay_range))
                return msg
            except Exception as exc:
                err = str(exc)
                print(f"\n    [API] Error (intento {attempt}/{retries}): {err[:120]}")
                if "rate_limit" in err.lower() or "429" in err:
                    time.sleep(30 * attempt)
                elif attempt < retries:
                    time.sleep(8 * attempt)
        return _fallback(row)


def run(input_path: str, output_path: str) -> None:
    with open(input_path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])

    if not rows:
        print(f"  [!] El CSV '{input_path}' no tiene filas.")
        return

    if _NEW_COLUMN not in fieldnames:
        fieldnames.append(_NEW_COLUMN)

    print(f"\n  Generando mensajes WhatsApp-agent para {len(rows)} negocios...\n")
    gen = WhatsAppAgentGenerator()

    for i, row in enumerate(rows, 1):
        name = (row.get(_COL_NAME) or "negocio")[:50]
        print(f"  [{i:>3}/{len(rows)}] {name:<50}", end=" ", flush=True)
        try:
            row[_NEW_COLUMN] = gen.generate(row)
            print("✓")
        except Exception as exc:
            row[_NEW_COLUMN] = _fallback(row)
            print(f">> fallback ({str(exc)[:50]})")

    with open(output_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n  [OK] {len(rows)} mensajes generados → '{output_path}'")
    print(f"       Nueva columna: '{_NEW_COLUMN}'\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera mensajes de venta para ofrecer un agente de WhatsApp a cada lead.",
    )
    parser.add_argument(
        "--input", default="leads_san_martin_peluquerias.csv",
        help="CSV de entrada (salida de main_v2.py)",
    )
    parser.add_argument(
        "--output", default=None,
        help="CSV de salida (default: <input>_agente.csv)",
    )
    args = parser.parse_args()
    output = args.output or args.input.replace(".csv", "_agente.csv")
    run(args.input, output)


if __name__ == "__main__":
    main()
