#!/usr/bin/env python3
"""
examen_bibliotecas.py — Examen de BIBLIOTECAS para la graduación (alpha3 en adelante)
====================================================================================
10 tareas NUEVAS (nunca están en la cosecha) que se califican con pruebas en el sandbox "ciencia":
pandas · numpy · scikit-learn · PyTorch · Keras · Flask · FastAPI · sqlite3 · SQLAlchemy · OpenCV
Uso:
  python3 examen_bibliotecas.py --verificar                 # las soluciones de referencia deben pasar 10/10
  python3 examen_bibliotecas.py --modelos arkani-alpha1 arkani-alpha3
"""
import os
import re
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

os.environ.setdefault("ARKANI_SANDBOX_IMAGEN", "arkani-sandbox-ciencia:latest")
os.environ.setdefault("ARKANI_SANDBOX_MEMORIA", "2g")
os.environ.setdefault("ARKANI_SANDBOX_TIEMPO", "180")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import requests
import arkani_taller as T

OLLAMA = "http://127.0.0.1:11434"
IMPORT = "from modulo import *\n"

TAREAS = [
    ("pandas_promedio", "Con pandas: función promedio_por_modalidad(df) que reciba un DataFrame con columnas "
     "'modalidad' y 'minutos' y devuelva un dict {modalidad: promedio de minutos redondeado a 1 decimal}.",
     "import pandas as pd\ndef promedio_por_modalidad(df):\n    return {k: round(float(v), 1) for k, v in df.groupby('modalidad')['minutos'].mean().items()}\n",
     IMPORT + "import pandas as pd\ndef test_a():\n    df=pd.DataFrame({'modalidad':['CT','CT','MR'],'minutos':[10,20,30]})\n    assert promedio_por_modalidad(df)=={'CT':15.0,'MR':30.0}\n"
     "def test_b():\n    df=pd.DataFrame({'modalidad':['US'],'minutos':[7]})\n    assert promedio_por_modalidad(df)=={'US':7.0}\n"),
    ("numpy_ventana", "Con numpy: función aplicar_ventana(hu, centro, ancho) que convierta una matriz de unidades "
     "Hounsfield a valores 0-255 (uint8) con la ventana dada (lo menor al mínimo → 0, lo mayor al máximo → 255, lineal en medio).",
     "import numpy as np\ndef aplicar_ventana(hu, centro, ancho):\n    lo, hi = centro - ancho / 2, centro + ancho / 2\n"
     "    x = (np.clip(np.asarray(hu, float), lo, hi) - lo) / (hi - lo) * 255\n    return np.round(x).astype(np.uint8)\n",
     IMPORT + "import numpy as np\ndef test_a():\n    r=aplicar_ventana(np.array([[-1000,40,1000]]),40,400)\n    assert r.dtype==np.uint8 and r.tolist()==[[0,128,255]]\n"
     "def test_b():\n    assert aplicar_ventana(np.array([240]),40,400).tolist()==[255]\n"),
    ("sklearn_clasificar", "Con scikit-learn: función entrenar_y_evaluar(X, y) que entrene una LogisticRegression "
     "(max_iter=1000), use train_test_split con test_size=0.3 y random_state=0, y devuelva la exactitud (accuracy) en prueba como float.",
     "from sklearn.linear_model import LogisticRegression\nfrom sklearn.model_selection import train_test_split\n"
     "def entrenar_y_evaluar(X, y):\n    a,b,c,d=train_test_split(X,y,test_size=0.3,random_state=0)\n"
     "    m=LogisticRegression(max_iter=1000).fit(a,c)\n    return float(m.score(b,d))\n",
     IMPORT + "import numpy as np\ndef test_a():\n    rng=np.random.default_rng(0)\n    X=np.vstack([rng.normal(-3,1,(60,2)),rng.normal(3,1,(60,2))]); y=np.array([0]*60+[1]*60)\n"
     "    acc=entrenar_y_evaluar(X,y)\n    assert isinstance(acc,float) and acc>0.95\n"),
    ("torch_regresion", "Con PyTorch: función ajustar_recta(x, y, pasos=500) que con torch.manual_seed(0), un parámetro w y uno b "
     "y el optimizador SGD (lr=0.05) minimice el error cuadrático medio y devuelva (w, b) como floats.",
     "import torch\ndef ajustar_recta(x, y, pasos=500):\n    torch.manual_seed(0)\n    x=torch.tensor(x,dtype=torch.float32); y=torch.tensor(y,dtype=torch.float32)\n"
     "    w=torch.zeros(1,requires_grad=True); b=torch.zeros(1,requires_grad=True)\n    opt=torch.optim.SGD([w,b],lr=0.05)\n"
     "    for _ in range(pasos):\n        opt.zero_grad(); loss=((w*x+b-y)**2).mean(); loss.backward(); opt.step()\n    return float(w), float(b)\n",
     IMPORT + "def test_a():\n    x=[0,1,2,3,4]; y=[1+2*v for v in x]\n    w,b=ajustar_recta(x,y,2000)\n    assert abs(w-2)<0.1 and abs(b-1)<0.2\n"),
    ("keras_forma", "Con Keras 3: función crear_modelo(n_entradas, n_clases) que devuelva un keras.Sequential con una capa "
     "Input de n_entradas, una Dense de 16 con relu y una Dense de n_clases con softmax.",
     "import keras\ndef crear_modelo(n_entradas, n_clases):\n    return keras.Sequential([keras.Input((n_entradas,)), keras.layers.Dense(16, activation='relu'),"
     " keras.layers.Dense(n_clases, activation='softmax')])\n",
     IMPORT + "import numpy as np\ndef test_a():\n    m=crear_modelo(4,3)\n    p=np.asarray(m.predict(np.zeros((2,4),dtype='float32'),verbose=0))\n"
     "    assert p.shape==(2,3) and abs(float(p[0].sum())-1)<1e-4\n"),
    ("flask_api", "Con Flask: función crear_app() que devuelva una app con la ruta GET /salud que responda JSON {\"ok\": true} "
     "y la ruta POST /suma que reciba JSON {\"a\":n,\"b\":m} y responda {\"resultado\": a+b}.",
     "from flask import Flask, request, jsonify\ndef crear_app():\n    app=Flask(__name__)\n    @app.get('/salud')\n    def salud(): return jsonify(ok=True)\n"
     "    @app.post('/suma')\n    def suma():\n        d=request.get_json(); return jsonify(resultado=d['a']+d['b'])\n    return app\n",
     IMPORT + "def test_a():\n    c=crear_app().test_client()\n    assert c.get('/salud').get_json()=={'ok':True}\n    assert c.post('/suma',json={'a':2,'b':3}).get_json()=={'resultado':5}\n"),
    ("fastapi_api", "Con FastAPI: variable app (FastAPI) con GET /pacientes/{pid} que devuelva {\"id\": pid} si pid es positivo y "
     "error 404 si no lo es.",
     "from fastapi import FastAPI, HTTPException\napp=FastAPI()\n@app.get('/pacientes/{pid}')\ndef paciente(pid:int):\n"
     "    if pid<=0: raise HTTPException(404)\n    return {'id':pid}\n",
     IMPORT + "from fastapi.testclient import TestClient\ndef test_a():\n    c=TestClient(app)\n    assert c.get('/pacientes/7').json()=={'id':7}\n    assert c.get('/pacientes/0').status_code==404\n"),
    ("sqlite_join", "Con sqlite3: función estudios_por_paciente(con) que reciba una conexión con tablas pacientes(id, nombre) y "
     "estudios(id, paciente_id) y devuelva una lista de tuplas (nombre, cantidad de estudios) ordenada por nombre, incluyendo "
     "pacientes con 0 estudios.",
     "def estudios_por_paciente(con):\n    return con.execute('SELECT p.nombre, COUNT(e.id) FROM pacientes p LEFT JOIN estudios e ON e.paciente_id=p.id "
     "GROUP BY p.id ORDER BY p.nombre').fetchall()\n",
     IMPORT + "import sqlite3\ndef test_a():\n    c=sqlite3.connect(':memory:')\n    c.executescript(\"CREATE TABLE pacientes(id INTEGER,nombre TEXT);CREATE TABLE estudios(id INTEGER,paciente_id INTEGER);"
     "INSERT INTO pacientes VALUES(1,'Bea'),(2,'Ana');INSERT INTO estudios VALUES(1,1),(2,1);\")\n"
     "    assert estudios_por_paciente(c)==[('Ana',0),('Bea',2)]\n"),
    ("sqlalchemy_modelo", "Con SQLAlchemy 2: clase Base (DeclarativeBase), modelo Estudio (tabla 'estudios', id entero primario, "
     "modalidad texto) y función contar(sesion, modalidad) que devuelva cuántos estudios hay de esa modalidad.",
     "from sqlalchemy import String, select, func\nfrom sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n"
     "class Base(DeclarativeBase): pass\nclass Estudio(Base):\n    __tablename__='estudios'\n    id: Mapped[int] = mapped_column(primary_key=True)\n"
     "    modalidad: Mapped[str] = mapped_column(String)\ndef contar(sesion, modalidad):\n"
     "    return sesion.scalar(select(func.count()).select_from(Estudio).where(Estudio.modalidad==modalidad))\n",
     IMPORT + "from sqlalchemy import create_engine\nfrom sqlalchemy.orm import Session\ndef test_a():\n    e=create_engine('sqlite://'); Base.metadata.create_all(e)\n"
     "    with Session(e) as s:\n        s.add_all([Estudio(modalidad='CT'),Estudio(modalidad='CT'),Estudio(modalidad='MR')]); s.commit()\n"
     "        assert contar(s,'CT')==2 and contar(s,'US')==0\n"),
    ("opencv_contornos", "Con OpenCV: función contar_objetos(imagen) que reciba una imagen binaria uint8 (0 y 255) y devuelva cuántos "
     "objetos (contornos externos) tiene.",
     "import cv2\ndef contar_objetos(imagen):\n    c,_=cv2.findContours(imagen,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)\n    return len(c)\n",
     IMPORT + "import numpy as np\ndef test_a():\n    im=np.zeros((50,50),np.uint8); im[5:10,5:10]=255; im[20:30,20:30]=255; im[40:45,2:8]=255\n    assert contar_objetos(im)==3\n"),
]


def pedir(modelo, pedido):
    msg = [{"role": "system", "content": "Eres un programador experto. Responde SOLO con un bloque ```python``` con el código completo "
                                         "(imports incluidos). Sin explicaciones."},
           {"role": "user", "content": pedido}]
    r = requests.post(f"{OLLAMA}/api/chat", json={"model": modelo, "messages": msg, "stream": False,
                                                   "options": {"temperature": 0.2, "num_ctx": 4096}}, timeout=900).json()
    t = re.sub(r"<think>.*?</think>", "", r.get("message", {}).get("content", ""), flags=re.S)
    m = re.search(r"```(?:python)?\n(.*?)```", t, re.S)
    return m.group(1) if m else t


def calificar(codigo, pruebas):
    r = T.ejecutar_en_sandbox(codigo, pruebas)
    p = len(re.findall(r"^def test_", pruebas, re.M))
    pasaron = p if r.get("ok") else int(r.get("pasaron", 0) or 0)
    return r.get("ok", False), pasaron, p


def examinar(modelos):
    res = {}
    for m in modelos:
        print(f"\n🧑‍🎓 {m}", flush=True)
        t_ok = p_ok = p_tot = 0
        for nombre, pedido, _, pruebas in TAREAS:
            ok, pas, tot = calificar(pedir(m, pedido), pruebas)
            t_ok += ok; p_ok += pas; p_tot += tot
            print(f"  {'✅' if ok else '❌'} {nombre:20} {pas}/{tot}", flush=True)
        res[m] = {"tareas": t_ok, "de": len(TAREAS), "pruebas": p_ok, "de_pruebas": p_tot}
    print("\n══════════ BIBLIOTECAS ══════════")
    for m, v in sorted(res.items(), key=lambda x: (-x[1]["tareas"], -x[1]["pruebas"])):
        print(f"{m:26} {v['tareas']}/{v['de']}  {v['pruebas']}/{v['de_pruebas']}")
    d = Path(T.LANG_DIR) / "examenes"; d.mkdir(exist_ok=True)
    (d / f"examen_bib_{datetime.now():%Y%m%d_%H%M}.json").write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verificar", action="store_true")
    ap.add_argument("--modelos", nargs="*", default=[])
    a = ap.parse_args()
    if a.verificar:
        bien = 0
        for nombre, _, ref, pruebas in TAREAS:
            ok, pas, tot = calificar(ref, pruebas)
            bien += ok
            print(f"  {'✅' if ok else '❌'} {nombre:20} {pas}/{tot}")
        print("✅ Examen de bibliotecas listo." if bien == len(TAREAS) else f"❌ Solo {bien}/{len(TAREAS)}: avisa a Claude.")
    else:
        examinar(a.modelos)
