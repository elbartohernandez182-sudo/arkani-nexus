p='arkani_habilidades.py'; s=open(p,encoding='utf-8').read()
func='''

FUENTES_RADIOLOGIA = ["radiopaedia.org", "radiologyassistant.nl", "epos.myesr.org", "seram.es"]


def buscar_fuentes_medicas(consulta: str):
    """Radiopaedia, Radiology Assistant, EPOS (ESR) y SERAM primero; Wikipedia como apoyo.
    Devuelve (texto_para_el_modelo, [(titulo, url)])."""
    textos, fuentes, vistos = [], [], set()
    for sitio in FUENTES_RADIOLOGIA:
        for titulo, url, resumen in _buscar_duckduckgo(f"{consulta} site:{sitio}", n=2):
            if url in vistos:
                continue
            vistos.add(url)
            fuentes.append((titulo[:80], url))
            textos.append(f"[{len(fuentes)}] {titulo} ({url}): {resumen[:450]}")
    t2, f2 = buscar_fuentes(consulta)
    for (titulo, url), bloque in zip(f2, t2.split("\\n\\n") if t2 else []):
        if url not in vistos and len(fuentes) < 8:
            fuentes.append((titulo, url))
            textos.append(f"[{len(fuentes)}] " + bloque.split("] ", 1)[-1])
    return "\\n\\n".join(textos), fuentes
'''
marca='\n\ndef buscar_web(consulta: str) -> str:'
assert s.count(marca)==1
s=s.replace(marca, func+marca)
open(p,'w',encoding='utf-8').write(s)

p='arkani_cerebro.py'; s=open(p,encoding='utf-8').read()
a='''def _contexto_wikipedia(pregunta: str):'''
b='''_PATRON_MEDICO = re.compile(r"[ií]ndice de|signo de|s[ií]ndrome|clasificaci[oó]n|escala de|criterios|bi-?rads|ti-?rads|"
                            r"hallazgos|diagn[oó]stico diferencial|para qu[eé] sirve|qu[eé] es (el|la|un|una)|"
                            r"radiol|tomograf|resonancia|ecograf|ultrasonido|rx |radiograf", re.I)


def _contexto_wikipedia(pregunta: str):'''
assert s.count(a)==1; s=s.replace(a,b,1)
a='''    if not _PATRON_DATO.search(pregunta):
        return "", False, []
    try:
        texto, fuentes = H.buscar_fuentes(pregunta)'''
b='''    medico = bool(_PATRON_MEDICO.search(pregunta))
    if not (medico or _PATRON_DATO.search(pregunta)):
        return "", False, []
    try:
        texto, fuentes = H.buscar_fuentes_medicas(pregunta) if medico else H.buscar_fuentes(pregunta)'''
assert s.count(a)==1; s=s.replace(a,b,1)
a='''"si no coinciden o no responden, dilo)]\\n" + texto[:3500]), True, fuentes'''
b='''"si no coinciden o no responden, dilo. En temas medicos NUNCA inventes formulas, valores de corte ni "
            "definiciones: si las fuentes no lo explican, di que no estas seguro)]\\n" + texto[:3500]), True, fuentes'''
assert s.count(a)==1; s=s.replace(a,b,1)
open(p,'w',encoding='utf-8').write(s)
print('OK')
