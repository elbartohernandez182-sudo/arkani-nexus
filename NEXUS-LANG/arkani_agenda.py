#!/usr/bin/env python3
"""
arkani_agenda.py — AGENDA de Arkani: citas, compromisos y recordatorios (asistente personal)
=============================================================================================
Guarda en /opt/arkani/NEXUS/NEXUS-AGENDA/agenda.db (SQLite). Lo usan:
  · el cerebro (herramientas agendar · ver_agenda · borrar_evento) → "agenda dentista mañana 5 pm"
  · Arkani Web v7 (pestaña 📅 AGENDA, avisos de recordatorio, /agenda.ics para el calendario del teléfono)
Entiende fechas en español: hoy, mañana, pasado mañana, el lunes, el próximo viernes, en 3 días, 15 de noviembre,
15/11, 2026-11-15 · horas: 17:00, 5 pm, 5:30 de la tarde, 9 de la mañana, mediodía.
Prueba:  python3 arkani_agenda.py --prueba
"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

DB = Path(os.environ.get("AGENDA_DB", "/opt/arkani/NEXUS/NEXUS-AGENDA/agenda.db"))
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
_SIN_ACENTO = str.maketrans("áéíóúñ", "aeioun")


def _con():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS eventos (id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, inicio TEXT NOT NULL,
                 duracion INTEGER DEFAULT 60, lugar TEXT DEFAULT '', notas TEXT DEFAULT '', recordar INTEGER DEFAULT 30,
                 avisado INTEGER DEFAULT 0, dueno TEXT DEFAULT 'cesar', creado TEXT)""")
    return c


# ── fechas y horas en español ────────────────────────────────────────────────
def interpretar_fecha(texto, hoy=None):
    hoy = hoy or dt.date.today()
    t = str(texto or "hoy").lower().strip().translate(_SIN_ACENTO)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        return dt.date.fromisoformat(t)
    if t in ("hoy", ""):
        return hoy
    if "pasado manana" in t:
        return hoy + dt.timedelta(days=2)
    if t.startswith("manana"):
        return hoy + dt.timedelta(days=1)
    m = re.search(r"en (\d+) (dia|semana)", t)
    if m:
        n = int(m.group(1))
        return hoy + dt.timedelta(days=n * (7 if m.group(2) == "semana" else 1))
    for i, d in enumerate(DIAS):
        if re.search(r"\b" + d.translate(_SIN_ACENTO) + r"\b", t):
            delta = (i - hoy.weekday()) % 7
            if delta == 0 or "proximo" in t or "que viene" in t:
                delta = delta or 7
            return hoy + dt.timedelta(days=delta)
    m = re.search(r"(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?", t)
    if m:
        a = int(m.group(3)) if m.group(3) else hoy.year
        f = dt.date(a, MESES.index(m.group(2)) + 1, int(m.group(1)))
        return f if m.group(3) or f >= hoy else f.replace(year=a + 1)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
    if m:
        a = int(m.group(3)) if m.group(3) else hoy.year
        a = a + 2000 if a < 100 else a
        f = dt.date(a, int(m.group(2)), int(m.group(1)))
        return f if m.group(3) or f >= hoy else f.replace(year=a + 1)
    raise ValueError(f"No entendí la fecha '{texto}'. Usa por ejemplo: mañana, el viernes, 15 de noviembre, 2026-11-15.")


def interpretar_hora(texto):
    t = str(texto or "").lower().strip().translate(_SIN_ACENTO)
    if not t:
        return dt.time(9, 0)
    if "mediodia" in t:
        return dt.time(12, 0)
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|a\.m\.|pm|p\.m\.|de la manana|de la tarde|de la noche|hrs?|h)?", t)
    if not m:
        raise ValueError(f"No entendí la hora '{texto}'. Usa por ejemplo: 17:00, 5 pm, 9 de la mañana.")
    h, mi, suf = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")
    if suf.startswith("p") or "tarde" in suf or "noche" in suf:
        h = h + 12 if h < 12 else h
    if (suf.startswith("a") or "manana" in suf) and h == 12:
        h = 0
    if not (0 <= h < 24 and 0 <= mi < 60):
        raise ValueError(f"Hora fuera de rango: '{texto}'")
    return dt.time(h, mi)


def _bonito(inicio):
    d = dt.datetime.fromisoformat(inicio)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} {d.year}, {d:%H:%M}"


# ── herramientas del cerebro ────────────────────────────────────────────────
def agendar(titulo: str, fecha: str = "hoy", hora: str = "", duracion_min: int = 60, lugar: str = "",
            notas: str = "", recordar_min: int = 30) -> str:
    """Agenda una cita, compromiso o recordatorio en la AGENDA de Arkani. Usala cuando pidan agendar, apuntar,
    recordar o programar algo con fecha u hora.

    Args:
        titulo: que es (ej. Dentista, Junta con Memo, Pagar la luz)
        fecha: hoy, mañana, el viernes, en 3 dias, 15 de noviembre o AAAA-MM-DD
        hora: 17:00, 5 pm, 9 de la mañana (vacio = 9:00)
        duracion_min: minutos que dura (60 por defecto)
        lugar: donde (opcional)
        notas: detalles (opcional)
        recordar_min: minutos antes para avisar (30 por defecto)
    """
    try:
        f, h = interpretar_fecha(fecha), interpretar_hora(hora)
    except ValueError as e:
        return str(e)
    inicio = dt.datetime.combine(f, h).isoformat(timespec="minutes")
    with _con() as c:
        choque = c.execute("SELECT titulo, inicio FROM eventos WHERE inicio = ?", (inicio,)).fetchone()
        cur = c.execute("INSERT INTO eventos (titulo, inicio, duracion, lugar, notas, recordar, creado) VALUES (?,?,?,?,?,?,?)",
                        (titulo.strip()[:200], inicio, int(duracion_min or 60), lugar or "", notas or "",
                         int(recordar_min if recordar_min is not None else 30), dt.datetime.now().isoformat(timespec="seconds")))
    aviso = f" ⚠ A esa misma hora ya tienes: {choque[0]}." if choque else ""
    return (f"Agendado #{cur.lastrowid}: {titulo} — {_bonito(inicio)}" + (f" en {lugar}" if lugar else "")
            + f". Te aviso {recordar_min} min antes en Arkani Web.{aviso}")


def ver_agenda(desde: str = "hoy", dias: int = 7) -> str:
    """Muestra la AGENDA (citas, compromisos y recordatorios) desde una fecha. Usala cuando pregunten que tienen
    agendado, que citas hay, que hay manana o esta semana.

    Args:
        desde: hoy, mañana, el lunes, 15 de noviembre o AAAA-MM-DD
        dias: cuantos dias mostrar (7 por defecto)
    """
    try:
        f = interpretar_fecha(desde)
    except ValueError as e:
        return str(e)
    a, b = dt.datetime.combine(f, dt.time()), dt.datetime.combine(f + dt.timedelta(days=int(dias or 7)), dt.time())
    with _con() as c:
        filas = c.execute("SELECT id, titulo, inicio, lugar FROM eventos WHERE inicio >= ? AND inicio < ? ORDER BY inicio",
                          (a.isoformat(), b.isoformat())).fetchall()
    hoy = dt.date.today()
    cab = f"Hoy es {DIAS[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]} {hoy.year}. "
    if not filas:
        return cab + f"No hay nada agendado del {f.day} de {MESES[f.month - 1]} en {dias} días."
    return cab + "Agenda:\n" + "\n".join(f"#{i} · {_bonito(ini)} · {t}" + (f" ({l})" if l else "") for i, t, ini, l in filas)


def borrar_evento(id_evento: int) -> str:
    """Borra un evento de la AGENDA por su numero (#). Usala cuando pidan cancelar o quitar una cita.

    Args:
        id_evento: numero del evento (lo muestra ver_agenda)
    """
    with _con() as c:
        f = c.execute("SELECT titulo, inicio FROM eventos WHERE id = ?", (int(id_evento),)).fetchone()
        if not f:
            return f"No existe el evento #{id_evento}."
        c.execute("DELETE FROM eventos WHERE id = ?", (int(id_evento),))
    return f"Cancelado #{id_evento}: {f[0]} ({_bonito(f[1])})."


agendar._arkani_timeout = 15
ver_agenda._arkani_timeout = 15
borrar_evento._arkani_timeout = 15
HERRAMIENTAS_AGENDA = {f.__name__: f for f in (agendar, ver_agenda, borrar_evento)}


# ── para Arkani Web (API, avisos, calendario .ics) ───────────────────────────
def lista(desde, hasta):
    with _con() as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM eventos WHERE inicio >= ? AND inicio < ? ORDER BY inicio",
                                           (desde, hasta))]


def pendientes_de_aviso():
    """Eventos cuyo momento de aviso ya llegó y no se han avisado (se marcan como avisados)."""
    ahora = dt.datetime.now()
    salida = []
    with _con() as c:
        for i, t, ini, rec, lug in c.execute("SELECT id, titulo, inicio, recordar, lugar FROM eventos WHERE avisado = 0").fetchall():
            cuando = dt.datetime.fromisoformat(ini)
            if cuando - dt.timedelta(minutes=rec) <= ahora <= cuando + dt.timedelta(minutes=60):
                salida.append({"id": i, "titulo": t, "inicio": ini, "lugar": lug, "texto": _bonito(ini)})
                c.execute("UPDATE eventos SET avisado = 1 WHERE id = ?", (i,))
    return salida


def ics():
    def esc(s):
        return str(s).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Dickman Corporation//Arkani Agenda//ES", "X-WR-CALNAME:Agenda Arkani"]
    with _con() as c:
        for i, t, ini, dur, lug, notas, rec in c.execute("SELECT id, titulo, inicio, duracion, lugar, notas, recordar FROM eventos"):
            a = dt.datetime.fromisoformat(ini)
            b = a + dt.timedelta(minutes=dur or 60)
            L += ["BEGIN:VEVENT", f"UID:arkani-{i}@dickman", f"DTSTAMP:{dt.datetime.now():%Y%m%dT%H%M%S}",
                  f"DTSTART:{a:%Y%m%dT%H%M%S}", f"DTEND:{b:%Y%m%dT%H%M%S}", f"SUMMARY:{esc(t)}"]
            if lug:
                L.append(f"LOCATION:{esc(lug)}")
            if notas:
                L.append(f"DESCRIPTION:{esc(notas)}")
            L += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(t)}", f"TRIGGER:-PT{int(rec or 30)}M", "END:VALARM",
                  "END:VEVENT"]
    L.append("END:VCALENDAR")
    return "\r\n".join(L) + "\r\n"


if __name__ == "__main__" and "--prueba" in sys.argv:
    hoy = dt.date(2026, 10, 29)    # jueves
    casos = {"mañana": "2026-10-30", "pasado mañana": "2026-10-31", "el lunes": "2026-11-02", "jueves": "2026-11-05",
             "el próximo viernes": "2026-10-30", "en 3 días": "2026-11-01", "15 de noviembre": "2026-11-15",
             "3 de enero": "2027-01-03", "15/11": "2026-11-15", "2026-12-24": "2026-12-24"}
    for t, esperado in casos.items():
        r = interpretar_fecha(t, hoy).isoformat()
        print(f"  {'✅' if r == esperado else '❌'} fecha {t!r:22} → {r}")
    for t, esperado in {"17:00": "17:00", "5 pm": "17:00", "5:30 de la tarde": "17:30", "9 de la mañana": "09:00",
                        "mediodía": "12:00", "8": "08:00", "21 hrs": "21:00"}.items():
        r = interpretar_hora(t).strftime("%H:%M")
        print(f"  {'✅' if r == esperado else '❌'} hora  {t!r:22} → {r}")
    print(agendar("Dentista", "mañana", "5 pm", lugar="Xalapa centro"))
    print(agendar("Junta con Memo", "mañana", "17:00"))
    print(ver_agenda("hoy", 3))
    print(borrar_evento(1))
    print(ics()[:160].replace("\r\n", " | "))
    print("AGENDA_OK")
