"""
bookings.py — Sistema de reservas de turnos a prueba de superposiciones (SQLite).

Modelo elegido:
- Varios barberos en paralelo  → capacidad por horario = cantidad de barberos.
- Slots fijos de 30 minutos    → cada turno ocupa 1 slot.

Cómo se evita el doble turno (3 capas):
1. UNIQUE(fecha, hora, barbero_id) → la DB rechaza un segundo turno para el mismo barbero
   en el mismo horario, aunque dos reservas lleguen en el mismo instante.
2. BEGIN IMMEDIATE → la reserva (buscar barbero libre + insertar) es atómica; serializa
   escrituras concurrentes y elimina la race condition del "leer-libre / escribir-los-dos".
3. La disponibilidad SIEMPRE se lee de la DB; el agente nunca la inventa.

La base de datos es la única fuente de verdad.
"""

import sqlite3
import os
from datetime import datetime, date

DB_PATH = "bookings.db"

# ── Configuración del negocio (personalizable por env para el demo) ───────────────────────
OPEN_HOUR    = int(os.environ.get("DEMO_OPEN_HOUR", 10))     # primer turno 10:00
CLOSE_HOUR   = int(os.environ.get("DEMO_CLOSE_HOUR", 20))    # último turno empieza 19:30
SLOT_MINUTES = 30
DIAS_CERRADO = {6}  # 0=lunes … 6=domingo  → domingo cerrado

# Barberos disponibles (capacidad = cantidad). Configurable: DEMO_BARBEROS="Lucas,Martín,Sofi"
BARBEROS = [b.strip() for b in os.environ.get("DEMO_BARBEROS", "Lucas,Martín,Sofi").split(",") if b.strip()]

# Servicios y precios (todos ocupan 1 slot de 30 min en este modelo)
SERVICIOS = {
    "corte":          6000,
    "corte + barba":  8500,
    "barba":          4000,
    "corte infantil": 5000,
    "diseño":         1500,
}

_DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS barberos (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre  TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS turnos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT    NOT NULL,           -- 'YYYY-MM-DD'
    hora        TEXT    NOT NULL,           -- 'HH:MM'
    barbero_id  INTEGER NOT NULL,
    servicio    TEXT    NOT NULL,
    cliente     TEXT    NOT NULL,
    telefono    TEXT,
    estado      TEXT    DEFAULT 'confirmado',
    creado_en   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (fecha, hora, barbero_id),       -- ← bloquea la superposición a nivel DB
    FOREIGN KEY (barbero_id) REFERENCES barberos(id)
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(_SCHEMA)
        for nombre in BARBEROS:
            conn.execute("INSERT OR IGNORE INTO barberos (nombre) VALUES (?)", (nombre,))


# ── Helpers de slots y fechas ─────────────────────────────────────────────────────────────

def _slots_del_dia() -> list[str]:
    """Lista de horarios 'HH:MM' de OPEN_HOUR a CLOSE_HOUR cada SLOT_MINUTES."""
    slots = []
    total_min = OPEN_HOUR * 60
    fin = CLOSE_HOUR * 60
    while total_min < fin:
        slots.append(f"{total_min // 60:02d}:{total_min % 60:02d}")
        total_min += SLOT_MINUTES
    return slots


def _parse_fecha(fecha: str) -> date | None:
    try:
        return datetime.strptime(fecha, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _normalizar_servicio(servicio: str) -> str | None:
    if not servicio:
        return None
    s = servicio.strip().lower()
    if s in SERVICIOS:
        return s
    # match laxo: "corte y barba" → "corte + barba"
    s2 = s.replace(" y ", " + ")
    if s2 in SERVICIOS:
        return s2
    for clave in SERVICIOS:
        if clave in s or s in clave:
            return clave
    return None


# ── API que usa el agente ───────────────────────────────────────────────────────────────

def ver_disponibilidad(fecha: str, servicio: str | None = None) -> dict:
    """
    Devuelve los horarios libres de un día (donde queda al menos un barbero sin turno).
    Filtra horarios pasados si la fecha es hoy.
    """
    d = _parse_fecha(fecha)
    if d is None:
        return {"ok": False, "error": "Fecha inválida. Usá formato YYYY-MM-DD."}
    if d < date.today():
        return {"ok": False, "error": "Esa fecha ya pasó."}
    if d.weekday() in DIAS_CERRADO:
        return {"ok": False, "error": f"El {_DIAS_ES[d.weekday()]} el local está cerrado.",
                "libres": []}

    capacidad = len(BARBEROS)
    todos = _slots_del_dia()

    with _connect() as conn:
        ocupacion = {
            row["hora"]: row["n"]
            for row in conn.execute(
                "SELECT hora, COUNT(*) AS n FROM turnos "
                "WHERE fecha = ? AND estado = 'confirmado' GROUP BY hora",
                (fecha,),
            ).fetchall()
        }

    ahora = datetime.now()
    libres = []
    for hora in todos:
        if d == date.today():
            h, m = map(int, hora.split(":"))
            if ahora.hour * 60 + ahora.minute >= h * 60 + m:
                continue  # horario ya pasado hoy
        if ocupacion.get(hora, 0) < capacidad:
            libres.append(hora)

    return {
        "ok": True,
        "fecha": fecha,
        "dia": _DIAS_ES[d.weekday()],
        "libres": libres,
        "servicio": _normalizar_servicio(servicio) if servicio else None,
    }


def reservar(fecha: str, hora: str, servicio: str, cliente: str,
             telefono: str | None = None) -> dict:
    """
    Reserva un turno de forma atómica y segura contra superposiciones.
    Asigna automáticamente un barbero libre. Devuelve dict con el resultado.
    """
    d = _parse_fecha(fecha)
    if d is None:
        return {"ok": False, "error": "Fecha inválida. Usá formato YYYY-MM-DD."}
    if d < date.today():
        return {"ok": False, "error": "Esa fecha ya pasó."}
    if d.weekday() in DIAS_CERRADO:
        return {"ok": False, "error": f"El {_DIAS_ES[d.weekday()]} el local está cerrado."}
    if hora not in _slots_del_dia():
        return {"ok": False, "error": f"'{hora}' no es un horario válido. "
                f"Atendemos de {OPEN_HOUR:02d}:00 a {CLOSE_HOUR:02d}:00 cada {SLOT_MINUTES} min."}
    if d == date.today():
        h, m = map(int, hora.split(":"))
        ahora = datetime.now()
        if ahora.hour * 60 + ahora.minute >= h * 60 + m:
            return {"ok": False, "error": "Ese horario ya pasó hoy."}

    serv = _normalizar_servicio(servicio)
    if serv is None:
        return {"ok": False, "error": f"No ofrecemos ese servicio. Disponibles: {', '.join(SERVICIOS)}."}
    if not cliente or not cliente.strip():
        return {"ok": False, "error": "Falta el nombre del cliente."}

    conn = _connect()
    try:
        # Transacción atómica: bloquea escrituras concurrentes → sin race condition.
        conn.execute("BEGIN IMMEDIATE")
        ocupados = {
            row["barbero_id"]
            for row in conn.execute(
                "SELECT barbero_id FROM turnos "
                "WHERE fecha = ? AND hora = ? AND estado = 'confirmado'",
                (fecha, hora),
            ).fetchall()
        }
        libre = conn.execute(
            "SELECT id, nombre FROM barberos WHERE id NOT IN "
            f"({','.join('?' * len(ocupados)) or 'NULL'}) ORDER BY id LIMIT 1",
            tuple(ocupados),
        ).fetchone()

        if libre is None:
            conn.execute("ROLLBACK")
            disp = ver_disponibilidad(fecha)
            return {
                "ok": False,
                "error": f"El {fecha} a las {hora} ya está completo (todos los barberos ocupados).",
                "alternativas": disp.get("libres", [])[:6],
            }

        cur = conn.execute(
            "INSERT INTO turnos (fecha, hora, barbero_id, servicio, cliente, telefono) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (fecha, hora, libre["id"], serv, cliente.strip(), telefono),
        )
        conn.execute("COMMIT")
        return {
            "ok": True,
            "turno_id": cur.lastrowid,
            "fecha": fecha,
            "dia": _DIAS_ES[d.weekday()],
            "hora": hora,
            "barbero": libre["nombre"],
            "servicio": serv,
            "precio": SERVICIOS[serv],
            "cliente": cliente.strip(),
        }
    except sqlite3.IntegrityError:
        # Backstop: si dos reservas compitieron, el UNIQUE rechaza la segunda.
        conn.execute("ROLLBACK")
        return {"ok": False, "error": "Ese horario se acaba de ocupar. Probá otro."}
    finally:
        conn.close()


def cancelar(turno_id: int) -> dict:
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE turnos SET estado = 'cancelado' WHERE id = ? AND estado = 'confirmado'",
            (turno_id,),
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": "No existe ese turno o ya estaba cancelado."}
        return {"ok": True, "turno_id": turno_id}


def listar_turnos(fecha: str | None = None) -> list[dict]:
    sql = (
        "SELECT t.id, t.fecha, t.hora, b.nombre AS barbero, t.servicio, t.cliente, "
        "t.telefono, t.estado FROM turnos t JOIN barberos b ON t.barbero_id = b.id "
        "WHERE t.estado = 'confirmado'"
    )
    params: tuple = ()
    if fecha:
        sql += " AND t.fecha = ?"
        params = (fecha,)
    sql += " ORDER BY t.fecha, t.hora, b.nombre"
    with _connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


if __name__ == "__main__":
    # Smoke test rápido del módulo
    init_db()
    print("Barberos:", BARBEROS, "| capacidad:", len(BARBEROS))
    print("Slots del día:", _slots_del_dia())
