"""
message_generator.py — Generates hyper-personalized sales messages via Groq or Anthropic.

Provider is selected automatically based on which key is present in the environment:
  GROQ_API_KEY      → Groq (free tier, Llama 3.1 70B) — recommended
  ANTHROPIC_API_KEY → Anthropic (Claude Haiku) — paid

Each message is tailored to the specific lead: name, rating, review count,
city (parsed from address), and a reference to the mockup we already built for them.
"""

import os
import time
import random
from typing import Optional

_GROQ_MODEL      = "llama-3.3-70b-versatile"
_ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"
_MAX_TOKENS      = 400

_PROMPT_TEMPLATE = """\
Eres un consultor de marketing digital especializado en ayudar a negocios locales a digitalizarse.

Redacta un mensaje de propuesta comercial en ESPAÑOL para este negocio que TODAVÍA NO tiene página web:

• Nombre del negocio: {name}
• Tipo de negocio: {category}
• Calificación en Google Maps: {rating} estrellas ({reviews} reseñas verificadas)
• Dirección: {address}
• Ya tenemos preparado su diseño web personalizado en: {mockup_path}

El mensaje DEBE:
1. Empezar con un saludo cálido y breve dirigido al negocio
2. Felicitarles por su excelente reputación citando explícitamente las estrellas y número de reseñas
3. Explicar de forma empática (sin alarmar) que sin web están perdiendo clientes potenciales cada día
4. Mencionar que YA tenemos listo su diseño web personalizado y exclusivo, haciendo referencia al archivo indicado
5. Incluir una llamada a la acción clara y con urgencia suave
6. Ser apto para enviar por WhatsApp o Email
7. Tono: profesional, cercano y empático — NADA agresivo ni genérico
8. Extensión: entre 150 y 200 palabras exactas

Escribe SOLO el mensaje, sin títulos, sin asuntos de email, sin explicaciones adicionales.\
"""


def _build_prompt(lead: dict, mockup_path: str) -> str:
    name = lead.get("business_name") or "el negocio"
    category = lead.get("category") or "negocio local"
    rating = lead.get("rating")
    user_ratings = lead.get("user_ratings")
    address = lead.get("address") or "tu localidad"

    rating_str = f"{rating:.1f}" if rating else "destacada"
    reviews_str = str(user_ratings) if user_ratings else "numerosas"

    return _PROMPT_TEMPLATE.format(
        name=name,
        category=category,
        rating=rating_str,
        reviews=reviews_str,
        address=address,
        mockup_path=mockup_path,
    )


def _fallback_message(lead: dict) -> str:
    name = lead.get("business_name", "el negocio")
    return (
        f"Hola equipo de {name}! Somos una agencia de diseño web y hemos preparado "
        f"un prototipo personalizado exclusivamente para ustedes. Con su excelente "
        f"reputación en Google Maps, una presencia web profesional les ayudaría a "
        f"captar muchos más clientes. ¿Les gustaría ver el diseño que ya tenemos listo? "
        f"¡Quedamos a disposición!"
    )


class MessageGenerator:
    """
    Generates sales messages via Groq (free) or Anthropic (paid).
    Auto-detects which provider to use based on available API keys.
    """

    def __init__(self, delay_range: tuple = (1.5, 3.5)):
        self._delay_range = delay_range
        self._provider = None
        self._client = None

        groq_key = os.environ.get("GROQ_API_KEY")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")

        if groq_key:
            from groq import Groq
            self._client = Groq(api_key=groq_key)
            self._provider = "groq"
            print(f"  [IA] Proveedor: Groq ({_GROQ_MODEL})")

        elif anthropic_key:
            import anthropic as _anthropic
            self._client = _anthropic.Anthropic(api_key=anthropic_key)
            self._provider = "anthropic"
            print(f"  [IA] Proveedor: Anthropic ({_ANTHROPIC_MODEL})")

        else:
            raise ValueError(
                "No se encontró GROQ_API_KEY ni ANTHROPIC_API_KEY en el .env. "
                "Configurá al menos una de las dos."
            )

    def generate(self, lead: dict, mockup_path: str, retries: int = 3) -> str:
        """
        Generates a personalized sales message for the lead.
        Returns the message text, or a fallback on permanent failure.
        """
        prompt = _build_prompt(lead, mockup_path)

        for attempt in range(1, retries + 1):
            try:
                if self._provider == "groq":
                    response = self._client.chat.completions.create(
                        model=_GROQ_MODEL,
                        max_tokens=_MAX_TOKENS,
                        messages=[{"role": "user", "content": prompt}],
                    )
                    message = response.choices[0].message.content.strip()

                else:  # anthropic
                    response = self._client.messages.create(
                        model=_ANTHROPIC_MODEL,
                        max_tokens=_MAX_TOKENS,
                        messages=[{"role": "user", "content": prompt}],
                    )
                    message = response.content[0].text.strip()

                time.sleep(random.uniform(*self._delay_range))
                return message

            except Exception as exc:
                err = str(exc)
                print(f"\n    [API] Error (intento {attempt}/{retries}): {err[:120]}")
                # Rate limit: esperar más
                if "rate_limit" in err.lower() or "429" in err:
                    time.sleep(30 * attempt)
                elif attempt < retries:
                    time.sleep(8 * attempt)

        return _fallback_message(lead)
