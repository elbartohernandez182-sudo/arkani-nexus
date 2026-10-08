#!/usr/bin/env python3
"""
NEXUS-RAD · Archivo 1 — Migración a UNIDADES MÉDICAS
=====================================================
Qué hace (sin borrar nada):
  1. Respaldo con fecha de nexus_rad.db (si algo sale mal se restaura con un comando).
  2. Crea las tablas nuevas: unidades_medicas y usuario_unidad.
  3. Agrega la columna unidad_id a pacientes y a la(s) tabla(s) de estudios.
  4. Crea la "Unidad principal" y le asigna TODO lo que ya existe (pacientes, estudios y usuarios).
  5. Verifica que los conteos de antes y después coincidan.

Uso:
  python3 migracion_unidades.py --simular      (muestra qué haría, no cambia nada)
  python3 migracion_unidades.py                (migra de verdad)
  python3 migracion_unidades.py --restaurar ARCHIVO_RESPALDO
"""
import os
import sys
import shutil
import sqlite3
import argparse
from pathlib import Path
from datetime import datetime

CANDIDATAS_DB = [Path("/opt/arkani/NEXUS/NEXUS-RAD/nexus_rad.db"), Path.home() / "NEXUS/NEXUS-RAD/nexus_rad.db"]

SQL_TABLAS = [
    """CREATE TABLE IF NOT EXISTS unidades_medicas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        tipo TEXT DEFAULT 'consultorio',          -- hospital | clinica | consultorio | gabinete
        clues TEXT,                               -- clave oficial de establecimientos de salud
        razon_social TEXT, rfc TEXT,
        direccion TEXT, municipio TEXT, estado TEXT, codigo_postal TEXT,
        telefono TEXT, correo TEXT,
        responsable_sanitario TEXT, cedula_responsable TEXT,
        logo_ruta TEXT, color_primario TEXT DEFAULT '#0b5ed7', color_secundario TEXT DEFAULT '#00b3a4',
        encabezado_reporte TEXT, pie_reporte TEXT,
        activa INTEGER DEFAULT 1,
        fecha_alta TEXT DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS usuario_unidad (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        unidad_id INTEGER NOT NULL REFERENCES unidades_medicas(id),
        rol TEXT NOT NULL DEFAULT 'radiologo',    -- admin_unidad | radiologo | medico_referente | tecnico | recepcion
        activo INTEGER DEFAULT 1,
        UNIQUE(usuario_id, unidad_id)
    )""",
    "CREATE INDEX IF NOT EXISTS ix_pacientes_nombre ON pacientes(nombre)",
]
ROL_EN_UNIDAD = {"admin": "admin_unidad", "administrador": "admin_unidad", "radiologo": "radiologo",
                 "medico": "medico_referente", "tecnico": "tecnico", "recepcion": "recepcion"}


def encontrar_db():
    for p in CANDIDATAS_DB:
        if p.exists():
            return p.resolve()
    sys.exit("❌ No encontré nexus_rad.db")


def tablas(cx):
    return [r[0] for r in cx.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def columnas(cx, tabla):
    return [r[1] for r in cx.execute(f"PRAGMA table_info({tabla})")]


def conteos(cx):
    return {t: cx.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tablas(cx) if not t.startswith("sqlite_")}


def migrar(simular=False):
    db = encontrar_db()
    cx = sqlite3.connect(db)
    ts = tablas(cx)
    if "pacientes" not in ts:
        sys.exit("❌ La base no tiene tabla 'pacientes'; no parece NEXUS-RAD.")
    con_unidad = ["pacientes"] + [t for t in ts if "estudio" in t.lower()]
    antes = conteos(cx)
    print(f"Base: {db}")
    print(f"Tablas que recibirán unidad_id: {', '.join(con_unidad)}")
    print(f"Registros actuales: " + ", ".join(f"{t}={n}" for t, n in antes.items()))
    if simular:
        print("🔎 SIMULACIÓN: no se cambió nada.")
        return

    respaldo = db.with_name(f"nexus_rad.respaldo_{datetime.now():%Y%m%d_%H%M%S}.db")
    cx.close()
    shutil.copy2(db, respaldo)
    print(f"💾 Respaldo: {respaldo}")
    cx = sqlite3.connect(db)
    try:
        cx.execute("BEGIN")
        for sql in SQL_TABLAS:
            cx.execute(sql)
        for t in con_unidad:
            if "unidad_id" not in columnas(cx, t):
                cx.execute(f"ALTER TABLE {t} ADD COLUMN unidad_id INTEGER REFERENCES unidades_medicas(id)")
                cx.execute(f"CREATE INDEX IF NOT EXISTS ix_{t}_unidad ON {t}(unidad_id)")
        fila = cx.execute("SELECT id FROM unidades_medicas ORDER BY id LIMIT 1").fetchone()
        uid = fila[0] if fila else cx.execute(
            "INSERT INTO unidades_medicas (nombre, tipo) VALUES ('Unidad principal', 'gabinete')").lastrowid
        for t in con_unidad:
            cx.execute(f"UPDATE {t} SET unidad_id=? WHERE unidad_id IS NULL", (uid,))
        if "usuarios" in ts:
            cols = columnas(cx, "usuarios")
            for usr_id, rol in cx.execute(f"SELECT id, {'rol' if 'rol' in cols else 'NULL'} FROM usuarios").fetchall():
                cx.execute("INSERT OR IGNORE INTO usuario_unidad (usuario_id, unidad_id, rol) VALUES (?,?,?)",
                           (usr_id, uid, ROL_EN_UNIDAD.get((rol or "").lower(), "radiologo")))
        despues = conteos(cx)
        perdidas = {t: (n, despues.get(t)) for t, n in antes.items() if despues.get(t) != n}
        if perdidas:
            raise RuntimeError(f"Los conteos no coinciden: {perdidas}")
        cx.commit()
    except Exception as e:
        cx.rollback()
        cx.close()
        shutil.copy2(respaldo, db)
        sys.exit(f"❌ Falló la migración y se restauró el respaldo: {e}")
    print(f"✅ Migración completa. Unidad principal id={uid}. Conteos verificados (sin pérdidas).")
    print("   Nuevas tablas: unidades_medicas, usuario_unidad · Columna unidad_id en: " + ", ".join(con_unidad))
    cx.close()


def restaurar(archivo):
    db = encontrar_db()
    shutil.copy2(db, db.with_name(f"nexus_rad.antes_de_restaurar_{datetime.now():%Y%m%d_%H%M%S}.db"))
    shutil.copy2(archivo, db)
    print(f"✅ Restaurado desde {archivo}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--restaurar")
    a = ap.parse_args()
    restaurar(a.restaurar) if a.restaurar else migrar(a.simular)
