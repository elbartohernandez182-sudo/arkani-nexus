# Inserta el registro de cuentas en arkani_web.py (una sola vez) y protege los archivos de cuentas en git
from pathlib import Path
p = Path('arkani_web.py'); s = p.read_text(encoding='utf-8')
if 'arkani_cuentas' in s:
    print('YA ESTABA')
else:
    marca = "if __name__ == '__main__':"
    assert s.count(marca) == 1, 'no encontre el arranque de arkani_web.py'
    bloque = '''# ── CUENTAS Y ROLES (Alpha / Manager) ──
try:
    from arkani_cuentas import registrar as _cuentas
    _cuentas(app, socketio, on_mensaje=on_mensaje, on_cambio=on_cambio_iniciar)
except Exception as _e:
    print(f"⚠️ Cuentas no disponibles: {_e}")

'''
    p.write_text(s.replace(marca, bloque + marca), encoding='utf-8')
    print('OK')
g = Path('/opt/arkani/NEXUS/.gitignore')
if g.exists():
    t = g.read_text()
    extra = [l for l in ('NEXUS-LANG/usuarios.json', 'NEXUS-LANG/.secret_key', 'NEXUS-LANG/accesos.log') if l not in t]
    if extra:
        g.write_text(t.rstrip('\n') + '\n' + '\n'.join(extra) + '\n')
    print('gitignore OK')
