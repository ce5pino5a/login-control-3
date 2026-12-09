"""Pantalla de acceso con contraseña de Login Control 3.0 (4-12-2026).

Se muestra en la ventana principal antes de construir la aplicación, con el diseño del manual de marca contROL
(«Pantalla de acceso»: tarjeta blanca, isotipo arriba, botón en azul eléctrico). La primera vez pide crear la
contraseña. Se guarda solo su huella (PBKDF2-SHA256 con sal) en acceso.json, junto a app.py.

Si se olvida la contraseña: cerrar Login Control y borrar acceso.json; al abrir se pide crear una nueva.
No cambia nada de lo que hace el programa: solo decide si se abre la ventana.
"""
import hashlib
import hmac
import json
import os
import secrets
import tkinter as tk

from PIL import Image, ImageTk

from . import config, theme

ARCHIVO = os.path.join(config.BASE_DIR, "acceso.json")
ITERACIONES = 240_000
MINIMO = 4

# Colores de la tarjeta clara (manual: «Pantalla de acceso»).
BLANCO = "#FFFFFF"
NOCHE = "#07172B"
GRIS = "#5B6B82"
BORDE = "#D3DDEA"
CAMPO = "#F5F8FC"
ELECTRICO = "#078EF4"
ELECTRICO_HOVER = "#2FA2F7"
ERROR = "#D93848"


def _huella(clave, sal, iteraciones=ITERACIONES):
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), iteraciones).hex()


def leer():
    """Datos guardados, o None si aún no hay contraseña (o el archivo no sirve)."""
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            datos = json.load(f)
        if isinstance(datos, dict) and datos.get("sal") and datos.get("huella"):
            return datos
    except (OSError, ValueError):
        pass
    return None


def guardar(clave):
    sal = secrets.token_hex(16)
    datos = {"version": 1, "algoritmo": "pbkdf2-sha256", "iteraciones": ITERACIONES,
             "sal": sal, "huella": _huella(clave, sal)}
    temporal = ARCHIVO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2)
    os.replace(temporal, ARCHIVO)


def comprobar(clave, datos=None):
    datos = datos or leer()
    if not datos:
        return False
    try:
        calculada = _huella(clave, datos["sal"], int(datos.get("iteraciones", ITERACIONES)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculada, str(datos["huella"]))


class PantallaAcceso:
    """Pide la contraseña dentro de root. esperar() devuelve True si se entró, False si se cerró la ventana."""

    def __init__(self, root):
        self.root = root
        self.resultado = tk.StringVar(master=root, value="")
        self.intentos = 0
        self.iso = None
        self.iconos = []
        self.marco = tk.Frame(root, background=theme.PALETTE["bg"])
        self.marco.pack(fill="both", expand=True)
        self._preparar_ventana()
        self.modo = "entrar" if leer() else "crear"
        self._construir()

    # Ventana e imágenes

    def _preparar_ventana(self):
        root = self.root
        root.title("contROL · Inicia sesión")
        root.configure(background=theme.PALETTE["bg"])
        ancho, alto = 470, 600
        x = max(0, (root.winfo_screenwidth() - ancho) // 2)
        y = max(0, (root.winfo_screenheight() - alto) // 2 - 30)
        root.geometry(f"{ancho}x{alto}+{x}+{y}")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", lambda: self.resultado.set("cerrar"))
        assets = os.path.join(config.BASE_DIR, "assets")
        try:
            with Image.open(os.path.join(assets, "isotipo-claro.png")) as original:
                iso = original.convert("RGBA")
            alto_iso = 88
            self.iso = ImageTk.PhotoImage(iso.resize((round(iso.width * alto_iso / iso.height), alto_iso),
                                                     Image.Resampling.LANCZOS), master=root)
        except (OSError, tk.TclError):
            self.iso = None
        try:
            with Image.open(os.path.join(assets, "logo.png")) as original:
                logo = original.convert("RGBA")
            self.iconos = [ImageTk.PhotoImage(logo.resize((s, s), Image.Resampling.LANCZOS), master=root)
                           for s in (16, 32, 48, 64, 128)]
            root.iconphoto(True, *self.iconos)
            ico = os.path.join(assets, "logo.ico")
            if os.name == "nt" and os.path.isfile(ico):
                root.iconbitmap(ico)
        except (OSError, tk.TclError):
            pass

    # Tarjeta

    def _construir(self):
        for hijo in self.marco.winfo_children():
            hijo.destroy()
        self.campos = []
        tarjeta = tk.Frame(self.marco, background=BLANCO, highlightthickness=1, highlightbackground=BORDE)
        tarjeta.place(relx=0.5, y=36, anchor="n", width=380)
        cuerpo = tk.Frame(tarjeta, background=BLANCO)
        cuerpo.pack(fill="both", expand=True, padx=34, pady=(30, 28))

        if self.iso is not None:
            tk.Label(cuerpo, image=self.iso, background=BLANCO).pack(pady=(0, 14))
        titulos = {"entrar": "Inicia sesión", "crear": "Crea tu contraseña", "cambiar": "Cambia tu contraseña"}
        tk.Label(cuerpo, text=titulos[self.modo], background=BLANCO, foreground=NOCHE,
                 font=theme.head_font(17)).pack()
        ayudas = {"entrar": "Login Control 3.0",
                  "crear": "Se pedirá cada vez que abras Login Control.",
                  "cambiar": "Escribe la actual y luego la nueva."}
        tk.Label(cuerpo, text=ayudas[self.modo], background=BLANCO, foreground=GRIS, font=(theme.UI_FAMILY, 9),
                 wraplength=300, justify="center").pack(pady=(4, 18))

        if self.modo == "entrar":
            self.clave = self._campo(cuerpo, "Contraseña")
        elif self.modo == "crear":
            self.nueva = self._campo(cuerpo, "Contraseña")
            self.repite = self._campo(cuerpo, "Repite la contraseña")
        else:
            self.clave = self._campo(cuerpo, "Contraseña actual")
            self.nueva = self._campo(cuerpo, "Contraseña nueva")
            self.repite = self._campo(cuerpo, "Repite la nueva")

        self.aviso = tk.Label(cuerpo, text="", background=BLANCO, foreground=ERROR, font=(theme.UI_FAMILY, 9),
                              wraplength=300, justify="center")
        self.aviso.pack(fill="x", pady=(2, 8))

        textos = {"entrar": "Entrar", "crear": "Guardar y entrar", "cambiar": "Guardar y entrar"}
        self.boton = tk.Button(cuerpo, text=textos[self.modo], command=self._aceptar, background=ELECTRICO,
                               foreground=BLANCO, activebackground=ELECTRICO_HOVER, activeforeground=BLANCO,
                               disabledforeground="#CFE6FC", relief="flat", borderwidth=0, cursor="hand2",
                               font=theme.bold_font(11), pady=9)
        self.boton.pack(fill="x")
        self.boton.bind("<Enter>", lambda e: self.boton.configure(background=ELECTRICO_HOVER))
        self.boton.bind("<Leave>", lambda e: self.boton.configure(background=ELECTRICO))

        if self.modo == "entrar":
            enlace = tk.Label(cuerpo, text="Cambiar contraseña", background=BLANCO, foreground=ELECTRICO,
                              cursor="hand2", font=(theme.UI_FAMILY, 9, "underline"))
            enlace.pack(pady=(14, 0))
            enlace.bind("<Button-1>", lambda e: self._cambiar_modo("cambiar"))
        elif self.modo == "cambiar":
            volver = tk.Label(cuerpo, text="Volver", background=BLANCO, foreground=ELECTRICO, cursor="hand2",
                              font=(theme.UI_FAMILY, 9, "underline"))
            volver.pack(pady=(14, 0))
            volver.bind("<Button-1>", lambda e: self._cambiar_modo("entrar"))

        tk.Label(self.marco, text="contROL  ·  acceso seguro", background=theme.PALETTE["bg"],
                 foreground=theme.PALETTE["muted"], font=(theme.UI_FAMILY, 8)).place(relx=0.5, rely=1.0, y=-16,
                                                                                    anchor="s")
        # La ventana toma el alto de la tarjeta (el modo «cambiar» tiene un campo más).
        self.root.update_idletasks()
        ancho, alto = 470, tarjeta.winfo_reqheight() + 100
        x = max(0, (self.root.winfo_screenwidth() - ancho) // 2)
        y = max(0, (self.root.winfo_screenheight() - alto) // 2 - 30)
        self.root.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.root.bind("<Return>", lambda e: self._aceptar())
        self.root.bind("<KP_Enter>", lambda e: self._aceptar())
        self.root.after(60, lambda: self.campos and self.campos[0].focus_force())

    def _campo(self, padre, etiqueta):
        tk.Label(padre, text=etiqueta, background=BLANCO, foreground=NOCHE, font=theme.bold_font(9),
                 anchor="w").pack(fill="x", pady=(0, 4))
        campo = tk.Entry(padre, show="•", background=CAMPO, foreground=NOCHE, insertbackground=NOCHE,
                         relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=BORDE,
                         highlightcolor=ELECTRICO, font=(theme.UI_FAMILY, 11),
                         selectbackground="#CFE6FC", selectforeground=NOCHE)
        campo.pack(fill="x", ipady=7, pady=(0, 12))
        self.campos.append(campo)
        return campo

    def _cambiar_modo(self, modo):
        self.modo = modo
        self._construir()

    def _error(self, texto):
        self.aviso.configure(text=texto)

    # Acciones

    def _aceptar(self):
        if str(self.boton["state"]) == "disabled":
            return
        if self.modo == "entrar":
            if comprobar(self.clave.get()):
                self.resultado.set("ok")
                return
            self.intentos += 1
            self.clave.delete(0, "end")
            # Una pausa que crece con cada fallo frena a quien prueba contraseñas a ciegas.
            espera = min(30, 2 * self.intentos) if self.intentos >= 3 else 0
            if espera:
                self._error(f"Contraseña incorrecta. Espera {espera} s para volver a intentarlo.")
                self.boton.configure(state="disabled")
                self.root.after(espera * 1000, self._reactivar)
            else:
                self._error("Contraseña incorrecta.")
            return
        if self.modo == "cambiar" and not comprobar(self.clave.get()):
            self.clave.delete(0, "end")
            self._error("La contraseña actual no es correcta.")
            return
        nueva, repite = self.nueva.get(), self.repite.get()
        if len(nueva) < MINIMO:
            self._error(f"Usa al menos {MINIMO} caracteres.")
            return
        if nueva != repite:
            self.repite.delete(0, "end")
            self._error("Las dos contraseñas no coinciden.")
            return
        try:
            guardar(nueva)
        except OSError as e:
            self._error(f"No se pudo guardar la contraseña: {e}")
            return
        self.resultado.set("ok")

    def _reactivar(self):
        if self.marco.winfo_exists():
            self.boton.configure(state="normal")
            self._error("")
            if self.campos:
                self.campos[0].focus_force()

    def esperar(self):
        self.root.wait_variable(self.resultado)
        entro = self.resultado.get() == "ok"
        self.root.unbind("<Return>")
        self.root.unbind("<KP_Enter>")
        self.marco.destroy()
        self.root.resizable(True, True)
        return entro


def pedir(root):
    """Muestra la pantalla de acceso en root y espera. True = entrar; False = se cerró la ventana."""
    return PantallaAcceso(root).esperar()
