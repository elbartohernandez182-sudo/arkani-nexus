#!/usr/bin/env python3
"""NEXUS-PACK v3 — ventana (tipo WinRAR). Requiere: python3-tk (Linux) o Python normal (Windows)."""
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import nexus_pack as NP

FONDO, TEXTO, ACENTO = "#0d1117", "#e6edf3", "#00e5ff"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("NEXUS-PACK v3 · Fractalizador")
        self.geometry("720x520")
        self.configure(bg=FONDO)
        self.entradas = []
        est = ttk.Style(self)
        est.theme_use("clam")
        est.configure("TButton", padding=8)
        est.configure("Horizontal.TProgressbar", troughcolor="#161b22", background=ACENTO)

        tk.Label(self, text="NEXUS-PACK v3", fg=ACENTO, bg=FONDO, font=("Helvetica", 18, "bold")).pack(pady=(12, 0))
        tk.Label(self, text="Deduplicación fractal · LZMA · AES-256 · verificación bit a bit",
                 fg="#8b949e", bg=FONDO).pack()

        barra = tk.Frame(self, bg=FONDO); barra.pack(pady=10)
        for txt, cmd in (("➕ Archivos", self.add_archivos), ("📁 Carpeta", self.add_carpeta),
                         ("🧹 Limpiar", self.limpiar), ("🗜 Comprimir", self.comprimir),
                         ("📦 Abrir .nxf3", self.abrir), ("✔ Verificar", self.verificar)):
            ttk.Button(barra, text=txt, command=cmd).pack(side="left", padx=3)

        fila = tk.Frame(self, bg=FONDO); fila.pack(fill="x", padx=14)
        tk.Label(fila, text="Contraseña (opcional):", fg=TEXTO, bg=FONDO).pack(side="left")
        self.pw = tk.Entry(fila, show="•", width=28); self.pw.pack(side="left", padx=6)

        self.lista = tk.Listbox(self, bg="#161b22", fg=TEXTO, selectbackground="#1f6feb",
                                font=("Courier", 10), borderwidth=0)
        self.lista.pack(fill="both", expand=True, padx=14, pady=10)
        self.prog = ttk.Progressbar(self, mode="determinate", maximum=1.0)
        self.prog.pack(fill="x", padx=14)
        self.estado = tk.Label(self, text="Agrega archivos o carpetas, o abre un .nxf3", fg="#8b949e", bg=FONDO)
        self.estado.pack(pady=8)
        self.paquete = None

    # ── utilidades ──
    def _pw(self):
        return self.pw.get() or None

    def _avisar(self, texto, frac):
        self.after(0, lambda: (self.estado.config(text=texto), self.prog.config(value=frac)))

    def _en_hilo(self, trabajo, al_terminar):
        def correr():
            try:
                r = trabajo()
                self.after(0, lambda: al_terminar(r))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("NEXUS-PACK", str(e)))
        threading.Thread(target=correr, daemon=True).start()

    # ── acciones ──
    def add_archivos(self):
        for f in filedialog.askopenfilenames(title="Elegir archivos"):
            self.entradas.append(f); self.lista.insert("end", "📄 " + f)

    def add_carpeta(self):
        d = filedialog.askdirectory(title="Elegir carpeta")
        if d:
            self.entradas.append(d); self.lista.insert("end", "📁 " + d)

    def limpiar(self):
        self.entradas.clear(); self.lista.delete(0, "end"); self.paquete = None
        self.prog.config(value=0); self.estado.config(text="Listo")

    def comprimir(self):
        if not self.entradas:
            return messagebox.showinfo("NEXUS-PACK", "Primero agrega archivos o una carpeta.")
        salida = filedialog.asksaveasfilename(defaultextension=".nxf3", filetypes=[("NEXUS-PACK", "*.nxf3")])
        if not salida:
            return
        pw = self._pw()
        self._en_hilo(lambda: NP.comprimir(self.entradas, salida, pw, self._avisar),
                      lambda r: messagebox.showinfo("NEXUS-PACK",
                          f"✅ {r['archivos']} archivos\n{r['original']/1e6:.2f} MB → {r['final']/1e6:.2f} MB"
                          f"\nAhorro: {r['ahorro_pct']}%\nBloques únicos: {r['bloques_unicos']}/{r['bloques_totales']}"
                          + ("\n🔒 Cifrado con contraseña" if r["cifrado"] else "")))

    def abrir(self):
        f = filedialog.askopenfilename(filetypes=[("NEXUS-PACK", "*.nxf3")])
        if not f:
            return
        try:
            r = NP.listar(f, self._pw())
        except Exception as e:
            return messagebox.showerror("NEXUS-PACK", str(e))
        self.limpiar(); self.paquete = f
        for ruta, tam in r["archivos"]:
            self.lista.insert("end", f"{tam:>12,}  {ruta}")
        self.estado.config(text=f"{len(r['archivos'])} archivos{' · 🔒' if r['cifrado'] else ''} — elige carpeta para extraer")
        destino = filedialog.askdirectory(title="¿Dónde extraer?")
        if destino:
            pw = self._pw()
            self._en_hilo(lambda: NP.extraer(f, destino, pw, self._avisar),
                          lambda n: messagebox.showinfo("NEXUS-PACK", f"✅ {n} archivos extraídos y verificados"))

    def verificar(self):
        f = self.paquete or filedialog.askopenfilename(filetypes=[("NEXUS-PACK", "*.nxf3")])
        if not f:
            return
        pw = self._pw()
        self._en_hilo(lambda: NP.extraer(f, password=pw, progreso=self._avisar, solo_verificar=True),
                      lambda n: messagebox.showinfo("NEXUS-PACK", f"✅ Íntegro: {n} archivos verificados"))


if __name__ == "__main__":
    App().mainloop()
