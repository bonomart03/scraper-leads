"""
mockup_generator.py — Generates a one-page HTML landing prototype per lead.

Uses Jinja2 + Tailwind CSS (CDN) so there are no local CSS build steps.
Output: mockups/<slug>.html
"""

import os
import re
import math
from typing import Optional

from jinja2 import Environment, BaseLoader

_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{{ name }}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    .star-filled { color: #FBBF24; }
    .star-empty  { color: #D1D5DB; }
  </style>
</head>
<body class="font-sans text-gray-800 bg-white">

  <!-- NAV -->
  <nav class="bg-white border-b border-gray-100 px-6 py-4 sticky top-0 z-50 shadow-sm">
    <div class="max-w-5xl mx-auto flex items-center justify-between">
      <span class="text-xl font-extrabold text-blue-900">{{ name }}</span>
      {% if phone %}
      <a href="tel:{{ phone }}"
         class="bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold px-5 py-2 rounded-full transition-colors">
        📞 {{ phone }}
      </a>
      {% endif %}
    </div>
  </nav>

  <!-- HERO -->
  <section class="bg-gradient-to-br from-blue-900 via-blue-800 to-indigo-900 text-white py-28 px-6">
    <div class="max-w-4xl mx-auto text-center">
      {% if category %}
      <span class="bg-yellow-400 text-blue-900 text-xs font-bold px-4 py-1.5 rounded-full uppercase tracking-widest">
        {{ category }}
      </span>
      {% endif %}
      <h1 class="text-5xl md:text-6xl font-extrabold mt-5 mb-5 leading-tight">
        {{ name }}
      </h1>
      {% if rating %}
      <div class="flex items-center justify-center gap-3 mb-8 flex-wrap">
        <span class="text-2xl">
          {% for _ in range(full_stars) %}<span class="star-filled">★</span>{% endfor %}
          {% if half_star %}<span class="star-filled" style="opacity:0.6">★</span>{% endif %}
          {% for _ in range(empty_stars) %}<span class="star-empty">★</span>{% endfor %}
        </span>
        <span class="text-blue-200 text-lg">
          {{ rating }}/5.0{% if user_ratings %} &mdash; {{ user_ratings }} reseñas en Google{% endif %}
        </span>
      </div>
      {% endif %}
      {% if phone %}
      <a href="tel:{{ phone }}"
         class="inline-flex items-center gap-2 bg-yellow-400 hover:bg-yellow-300 text-blue-900 font-extrabold px-9 py-4 rounded-full text-xl transition-all hover:scale-105 shadow-2xl">
        📞 Llamar ahora
      </a>
      {% endif %}
    </div>
  </section>

  <!-- ABOUT -->
  <section class="py-20 px-6 bg-gray-50">
    <div class="max-w-4xl mx-auto text-center">
      <h2 class="text-3xl font-bold text-blue-900 mb-3">Bienvenidos a {{ name }}</h2>
      <div class="w-16 h-1 bg-yellow-400 mx-auto mb-6 rounded-full"></div>
      <p class="text-gray-600 text-lg leading-relaxed max-w-2xl mx-auto">
        Somos {{ "un " + (category | lower) if category else "un negocio" }} con una larga trayectoria
        ofreciendo un servicio de calidad a nuestros clientes.
        {% if user_ratings %}
        Contamos con la confianza de nuestra comunidad, reflejada en
        <strong>{{ user_ratings }} valoraciones</strong> en Google Maps.
        {% endif %}
      </p>
    </div>
  </section>

  <!-- STATS -->
  {% if rating or user_ratings %}
  <section class="py-16 px-6 bg-white">
    <div class="max-w-4xl mx-auto">
      <div class="grid grid-cols-1 {{ 'md:grid-cols-2' if rating and user_ratings else '' }} gap-8">
        {% if rating %}
        <div class="bg-blue-50 rounded-2xl p-8 text-center border border-blue-100">
          <div class="text-yellow-400 text-4xl mb-2">★</div>
          <div class="text-6xl font-extrabold text-blue-900 mb-1">{{ rating }}</div>
          <p class="text-gray-500 font-medium">Calificación en Google Maps</p>
        </div>
        {% endif %}
        {% if user_ratings %}
        <div class="bg-blue-50 rounded-2xl p-8 text-center border border-blue-100">
          <div class="text-blue-400 text-4xl mb-2">💬</div>
          <div class="text-6xl font-extrabold text-blue-900 mb-1">{{ user_ratings }}</div>
          <p class="text-gray-500 font-medium">Reseñas verificadas</p>
        </div>
        {% endif %}
      </div>
    </div>
  </section>
  {% endif %}

  <!-- CONTACT -->
  <section class="py-20 px-6 bg-gray-50">
    <div class="max-w-4xl mx-auto">
      <h2 class="text-3xl font-bold text-blue-900 text-center mb-3">Cómo encontrarnos</h2>
      <div class="w-16 h-1 bg-yellow-400 mx-auto mb-10 rounded-full"></div>
      <div class="grid grid-cols-1 {{ 'md:grid-cols-2' if phone and address else '' }} gap-6">
        {% if phone %}
        <div class="bg-white rounded-2xl p-8 shadow-sm border border-gray-100 text-center">
          <div class="w-14 h-14 bg-blue-100 rounded-full flex items-center justify-center text-2xl mx-auto mb-4">📞</div>
          <h3 class="font-bold text-blue-900 text-lg mb-2">Teléfono</h3>
          <a href="tel:{{ phone }}" class="text-blue-600 text-xl font-semibold hover:underline">{{ phone }}</a>
        </div>
        {% endif %}
        {% if address %}
        <div class="bg-white rounded-2xl p-8 shadow-sm border border-gray-100 text-center">
          <div class="w-14 h-14 bg-blue-100 rounded-full flex items-center justify-center text-2xl mx-auto mb-4">📍</div>
          <h3 class="font-bold text-blue-900 text-lg mb-2">Dirección</h3>
          <p class="text-gray-600 leading-relaxed">{{ address }}</p>
        </div>
        {% endif %}
      </div>
    </div>
  </section>

  <!-- REVIEWS -->
  {% if reviews %}
  <section class="py-20 px-6 bg-white">
    <div class="max-w-4xl mx-auto">
      <h2 class="text-3xl font-bold text-blue-900 text-center mb-3">Lo que dicen nuestros clientes</h2>
      <div class="w-16 h-1 bg-yellow-400 mx-auto mb-10 rounded-full"></div>
      <div class="grid grid-cols-1 {{ reviews_grid }} gap-6">
        {% for review in reviews %}
        <div class="bg-gray-50 rounded-2xl p-7 border border-gray-100">
          <div class="text-yellow-400 text-xl mb-3">★★★★★</div>
          <p class="text-gray-700 italic leading-relaxed">&ldquo;{{ review.text }}&rdquo;</p>
          {% if review.author %}
          <div class="mt-4 flex items-center gap-3">
            <div class="w-9 h-9 bg-blue-200 rounded-full flex items-center justify-center text-blue-700 font-bold text-sm shrink-0">
              {{ review.author[0] | upper }}
            </div>
            <span class="text-gray-500 text-sm font-medium">{{ review.author }}</span>
          </div>
          {% endif %}
        </div>
        {% endfor %}
      </div>
    </div>
  </section>
  {% endif %}

  <!-- CTA -->
  <section class="py-20 px-6 bg-gradient-to-r from-blue-900 to-indigo-900 text-white text-center">
    <div class="max-w-3xl mx-auto">
      <h2 class="text-4xl font-extrabold mb-4">¿Listo para visitarnos?</h2>
      <p class="text-blue-200 text-lg mb-8">Estamos aquí para atenderte. ¡Contáctanos hoy mismo!</p>
      {% if phone %}
      <a href="tel:{{ phone }}"
         class="inline-flex items-center gap-2 bg-yellow-400 hover:bg-yellow-300 text-blue-900 font-extrabold px-10 py-4 rounded-full text-xl transition-all hover:scale-105 shadow-2xl">
        📞 {{ phone }}
      </a>
      {% endif %}
      {% if address %}
      <p class="mt-6 text-blue-300 text-sm">📍 {{ address }}</p>
      {% endif %}
    </div>
  </section>

  <!-- FOOTER -->
  <footer class="bg-gray-900 text-gray-400 py-10 px-6 text-center">
    <h3 class="text-white font-bold text-lg mb-1">{{ name }}</h3>
    {% if category %}<p class="text-gray-500 text-sm mb-4">{{ category }}</p>{% endif %}
    <hr class="border-gray-700 mb-6">
    <p class="text-xs text-gray-600">
      © 2025 {{ name }}. Todos los derechos reservados.
      Diseño web por <span class="text-gray-400 font-semibold">WebPro Agency</span>
    </p>
    <p class="text-xs text-gray-700 mt-1">Prototipo de diseño generado automáticamente</p>
  </footer>

</body>
</html>
"""

_env = Environment(loader=BaseLoader())
_template = _env.from_string(_TEMPLATE)


def _slug(name: str) -> str:
    """Convert a business name to a safe filename slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[áàä]", "a", slug)
    slug = re.sub(r"[éèë]", "e", slug)
    slug = re.sub(r"[íìï]", "i", slug)
    slug = re.sub(r"[óòö]", "o", slug)
    slug = re.sub(r"[úùü]", "u", slug)
    slug = re.sub(r"[ñ]", "n", slug)
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = slug.strip("_")
    return slug[:60] or "negocio"


def _star_parts(rating: Optional[float]) -> dict:
    if not rating:
        return {"full_stars": 0, "half_star": False, "empty_stars": 5}
    full = int(rating)
    half = (rating - full) >= 0.4
    empty = 5 - full - (1 if half else 0)
    return {"full_stars": full, "half_star": half, "empty_stars": max(0, empty)}


def generate_mockup(lead: dict, output_dir: str = "mockups") -> str:
    """
    Renders the HTML mockup for a single lead.
    Returns the relative path to the generated file (e.g. 'mockups/mi_negocio.html').
    """
    os.makedirs(output_dir, exist_ok=True)

    name = lead.get("business_name") or "Mi Negocio"
    rating = lead.get("rating")
    user_ratings = lead.get("user_ratings")
    reviews = lead.get("reviews") or []

    n_reviews = len(reviews)
    if n_reviews >= 3:
        reviews_grid = "md:grid-cols-3"
    elif n_reviews == 2:
        reviews_grid = "md:grid-cols-2"
    else:
        reviews_grid = ""

    context = {
        "name": name,
        "category": lead.get("category"),
        "phone": lead.get("phone"),
        "address": lead.get("address"),
        "rating": rating,
        "user_ratings": user_ratings,
        "reviews": reviews,
        "reviews_grid": reviews_grid,
        **_star_parts(rating),
    }

    html = _template.render(**context)
    filename = f"{_slug(name)}.html"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w", encoding="utf-8") as fh:
        fh.write(html)

    return filepath
