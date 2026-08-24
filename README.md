# Scraper de leads

Busca comercios en Google Maps, los puntúa por probabilidad de conversión,
genera un mockup de sitio web para cada uno y redacta el mensaje de venta con
un LLM. La salida es un CSV ordenado por score.

```bash
pip install -r requirements.txt
cp .env.example .env          # cargá tus claves
python main_v2.py "peluquerías" "San Martín, Buenos Aires" --max 150 --top 50
```

## El criterio de puntuación

El lead que vale es el que **no tiene sitio web** pero sí reseñas: un comercio
con clientes y sin presencia propia. `scorer.py` cruza eso con la calificación,
el total de reseñas y si está verificado.

## Qué no está en el repositorio

Las bases que produjo la herramienta —`leads.db`, `bookings.db` y los `.csv`—
llevan nombre, teléfono y dirección de comercios reales, así que quedan fuera
por `.gitignore`. El repositorio publica la herramienta; los datos se generan
corriéndola.

Los mockups de `mockups/` sí entran: son la muestra de lo que produce, y no
contienen datos de contacto.
