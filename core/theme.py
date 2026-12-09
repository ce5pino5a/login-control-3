"""Tema visual oscuro de Login Control 3.0, hecho sobre el tema 'clam' de ttk (sin dependencias nuevas).

apply(root) se llama una vez, antes de crear los widgets. Los colores están en PALETTE para cambiarlos en un
solo lugar; los widgets clásicos de tk (Text, Listbox, Canvas, Toplevel) los toman de la base de opciones.

4-12-2026: colores y letras del manual de marca contROL (azul noche de fondo, cian señal de acento, azul
eléctrico en los botones principales; Inter para el texto y Montserrat para los títulos). Si esas letras no
están instaladas ni en assets/fuentes, se usa Segoe UI como antes. Solo cambia el aspecto.
"""
import glob
import os
import tkinter as tk
from tkinter import font as tkfont, ttk

PALETTE = {
    "bg": "#07172B",         # azul noche: fondo de la ventana
    "surface": "#0B2038",    # paneles y pestañas
    "surface2": "#122B4A",   # campos, botones, filas
    "border": "#1F3E66",
    "text": "#FFFFFF",       # blanco: texto y aire
    "muted": "#9FB4CE",
    "accent": "#0AEFF7",     # cian señal: lo que debe llamar la atención
    "accent_hover": "#04C6E9",  # cian texto
    "accent_text": "#07172B",
    "primary": "#078EF4",    # azul eléctrico: botones principales y enlaces
    "primary_hover": "#2FA2F7",
    "primary_text": "#FFFFFF",
    "danger": "#FF5D6C",
    "ok": "#3ecf8e",
    "warn": "#ffb020",
    "select": "#0F4475",     # fondo de lo seleccionado en listas
    "canvas": "#051121",     # fondo de la cuadrícula de pantallas
}

# Colores de los textos del chat del asistente.
CHAT = {"tu": PALETTE["accent_hover"], "claude": PALETTE["text"],
        "herramienta": PALETTE["muted"], "error": PALETTE["danger"]}

# Familias de letra; apply() las cambia por Inter y Montserrat si están disponibles.
UI_FAMILY, UI_BOLD_FAMILY, HEAD_FAMILY = "Segoe UI", "Segoe UI Semibold", "Segoe UI Semibold"
FONT = (UI_FAMILY, 10)
FONT_SMALL = (UI_FAMILY, 10)
FONT_BOLD = (UI_BOLD_FAMILY, 10)
FONT_TITLE = (HEAD_FAMILY, 19)
MONO = ("Consolas", 9)

_FONTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fuentes")
_fonts_loaded = False


def _load_private_fonts():
    """Carga para este programa (sin instalarlas en Windows) las .ttf/.otf de assets/fuentes, si hay."""
    global _fonts_loaded
    if _fonts_loaded or os.name != "nt":
        return
    _fonts_loaded = True
    try:
        import ctypes
        add = ctypes.windll.gdi32.AddFontResourceExW
        for path in glob.glob(os.path.join(_FONTS_DIR, "*.[to]tf")):
            add(path, 0x10, 0)  # FR_PRIVATE
    except (AttributeError, OSError):
        pass


def _pick_fonts(root):
    """Elige Inter / Montserrat si existen; si no, deja Segoe UI."""
    global UI_FAMILY, UI_BOLD_FAMILY, HEAD_FAMILY, FONT, FONT_SMALL, FONT_BOLD, FONT_TITLE
    _load_private_fonts()
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        return

    def first(*names):
        return next((n for n in names if n in families), None)

    ui = first("Inter", "Inter Regular")
    if ui:
        UI_FAMILY = ui
        UI_BOLD_FAMILY = first("Inter SemiBold", "Inter Semi Bold", "Inter Medium") or ui
    head = first("Montserrat ExtraBold", "Montserrat Bold", "Montserrat")
    if head:
        HEAD_FAMILY = head
    elif ui:
        HEAD_FAMILY = UI_BOLD_FAMILY
    FONT = (UI_FAMILY, 10)
    FONT_SMALL = (UI_FAMILY, 10)
    FONT_BOLD = bold_font(10)
    FONT_TITLE = head_font(19)


def bold_font(size):
    """Letra de texto en seminegrita (Inter SemiBold si está)."""
    # Una familia sin peso en el nombre (p. ej. Inter variable) necesita «bold» para no salir normal.
    return (UI_BOLD_FAMILY, size, "bold") if UI_BOLD_FAMILY == UI_FAMILY else (UI_BOLD_FAMILY, size)


def head_font(size):
    """Letra de títulos (Montserrat si está) en el tamaño pedido."""
    return (HEAD_FAMILY, size, "bold") if HEAD_FAMILY in ("Montserrat", UI_FAMILY) else (HEAD_FAMILY, size)


# Widgets que ya se desplazan solos: la rueda sobre ellos no mueve la pestaña.
_OWN_SCROLL = ("Text", "Listbox", "Treeview", "TCombobox", "TSpinbox", "Canvas")


class ScrollTab:
    """Pestaña con barra de desplazamiento vertical. Se construye dentro de .body como en un Frame.

    La barra solo aparece si el contenido no cabe; la rueda del ratón desplaza la pestaña cuando el puntero
    está sobre ella (salvo encima de listas y cuadros de texto, que tienen su propio desplazamiento).
    """

    def __init__(self, notebook, text):
        self.outer = ttk.Frame(notebook)
        notebook.add(self.outer, text=text)
        self.canvas = tk.Canvas(self.outer, background=PALETTE["surface"], highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self.outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self._refresh())
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self.window, width=e.width),
                                                   self._refresh()))

    def _refresh(self):
        self.canvas.configure(scrollregion=(0, 0, self.body.winfo_reqwidth(), self.body.winfo_reqheight()))

    def _on_scroll(self, first, last):
        self.bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self.bar.pack_forget()
        elif not self.bar.winfo_ismapped():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _wheel(self, event):
        if self.bar.winfo_ismapped():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def bind_wheel(self, widget=None):
        """Llamar después de construir la pestaña: conecta la rueda a todo lo que hay dentro."""
        widget = widget or self.body
        if widget.winfo_class() not in _OWN_SCROLL:
            widget.bind("<MouseWheel>", self._wheel, add="+")
        for child in widget.winfo_children():
            self.bind_wheel(child)


def apply(root):
    p = PALETTE
    _pick_fonts(root)
    root.configure(background=p["bg"])
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=FONT[0], size=FONT[1])
        except tk.TclError:
            pass

    # Widgets clásicos de tk: se pintan desde la base de opciones.
    for pattern, value in {
        "*Toplevel.background": p["bg"],
        "*Text.background": p["surface2"], "*Text.foreground": p["text"],
        "*Text.insertBackground": p["text"], "*Text.selectBackground": p["select"],
        "*Text.selectForeground": p["text"], "*Text.relief": "flat", "*Text.borderWidth": 0,
        "*Text.highlightThickness": 1, "*Text.highlightBackground": p["border"],
        "*Text.highlightColor": p["accent"], "*Text.padX": 10, "*Text.padY": 8,
        "*Listbox.background": p["surface2"], "*Listbox.foreground": p["text"],
        "*Listbox.selectBackground": p["select"], "*Listbox.selectForeground": p["text"],
        "*Listbox.relief": "flat", "*Listbox.borderWidth": 0, "*Listbox.highlightThickness": 1,
        "*Listbox.highlightBackground": p["border"], "*Listbox.highlightColor": p["accent"],
        "*TCombobox*Listbox.background": p["surface2"], "*TCombobox*Listbox.foreground": p["text"],
        "*TCombobox*Listbox.selectBackground": p["select"],
        "*TCombobox*Listbox.selectForeground": p["text"],
        "*Menu.background": p["surface2"], "*Menu.foreground": p["text"],
        "*Menu.activeBackground": p["select"], "*Menu.activeForeground": p["text"],
        "*Menu.relief": "flat", "*Menu.borderWidth": 0,
    }.items():
        root.option_add(pattern, value)

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=p["surface"], foreground=p["text"], fieldbackground=p["surface2"],
                bordercolor=p["border"], lightcolor=p["surface"], darkcolor=p["surface"],
                troughcolor=p["bg"], focuscolor=p["accent"], selectbackground=p["select"],
                selectforeground=p["text"], insertcolor=p["text"], font=FONT_SMALL)
    s.map(".", foreground=[("disabled", p["muted"])])

    s.configure("TFrame", background=p["surface"])
    s.configure("App.TFrame", background=p["bg"])
    s.configure("Header.TFrame", background=p["bg"])
    s.configure("TLabel", background=p["surface"], foreground=p["text"])
    s.configure("Hint.TLabel", foreground=p["muted"])
    s.configure("Title.TLabel", background=p["bg"], foreground=p["text"], font=FONT_TITLE)
    s.configure("Badge.TLabel", background=p["bg"], foreground=p["muted"], font=FONT_SMALL)
    s.configure("Recording.TLabel", foreground=p["danger"], font=FONT_BOLD)

    s.configure("TLabelframe", background=p["surface"], bordercolor=p["border"], relief="solid",
                borderwidth=1, padding=(10, 8))
    s.configure("TLabelframe.Label", background=p["surface"], foreground=p["accent_hover"], font=FONT_BOLD)

    s.configure("TButton", background=p["surface2"], foreground=p["text"], bordercolor=p["border"],
                lightcolor=p["surface2"], darkcolor=p["surface2"], padding=(12, 8), relief="flat")
    s.map("TButton",
          background=[("disabled", p["surface"]), ("pressed", p["border"]), ("active", p["border"])],
          bordercolor=[("focus", p["accent"])],
          lightcolor=[("active", p["border"])], darkcolor=[("active", p["border"])])
    # Botón principal: azul eléctrico con texto blanco (manual de marca, «botones y enlaces»).
    s.configure("Accent.TButton", background=p["primary"], foreground=p["primary_text"], bordercolor=p["primary"],
                lightcolor=p["primary"], darkcolor=p["primary"], font=FONT_BOLD)
    s.map("Accent.TButton",
          background=[("disabled", p["surface2"]), ("pressed", p["primary"]), ("active", p["primary_hover"])],
          foreground=[("disabled", p["muted"])],
          bordercolor=[("disabled", p["border"]), ("focus", p["accent"]), ("active", p["primary_hover"])],
          lightcolor=[("active", p["primary_hover"])], darkcolor=[("active", p["primary_hover"])])
    s.configure("Danger.TButton", foreground=p["danger"])

    s.configure("TNotebook", background=p["bg"], borderwidth=0, tabmargins=(0, 4, 0, 0))
    s.configure("TNotebook.Tab", background=p["bg"], foreground=p["muted"], padding=(12, 9),
                bordercolor=p["bg"], lightcolor=p["bg"], borderwidth=0)
    s.map("TNotebook.Tab",
          background=[("selected", p["surface"]), ("active", p["surface2"])],
          foreground=[("selected", p["text"]), ("active", p["text"])],
          lightcolor=[("selected", p["accent"])])

    for widget in ("TEntry", "TSpinbox", "TCombobox"):
        s.configure(widget, fieldbackground=p["surface2"], foreground=p["text"], bordercolor=p["border"],
                    lightcolor=p["surface2"], darkcolor=p["surface2"], arrowcolor=p["muted"], padding=7,
                    background=p["surface2"])
        s.map(widget, bordercolor=[("focus", p["accent"])], lightcolor=[("focus", p["accent"])],
              fieldbackground=[("readonly", p["surface2"]), ("disabled", p["surface"])],
              foreground=[("disabled", p["muted"])], arrowcolor=[("active", p["text"])])

    for widget in ("TCheckbutton", "TRadiobutton"):
        s.configure(widget, background=p["surface"], foreground=p["text"], indicatorbackground=p["surface2"],
                    indicatorforeground=p["text"], indicatorcolor=p["surface2"], upperbordercolor=p["border"],
                    lowerbordercolor=p["border"], indicatorsize=14, indicatormargin=(0, 0, 6, 0))
        # Marca visible y contrastada sobre el acento, también sin depender solo del color.
        s.map(widget, background=[("active", p["surface"])],
              indicatorbackground=[("disabled", p["surface2"]), ("selected", p["accent"]), ("active", p["border"])],
              indicatorcolor=[("selected", p["accent"]), ("pressed", p["border"])],
              indicatorforeground=[("selected", p["accent_text"])],
              upperbordercolor=[("selected", p["accent"])], lowerbordercolor=[("selected", p["accent"])])

    s.configure("Treeview", background=p["surface2"], fieldbackground=p["surface2"], foreground=p["text"],
                bordercolor=p["border"], rowheight=36)
    s.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", p["text"])])
    s.configure("Treeview.Heading", background=p["surface"], foreground=p["muted"], bordercolor=p["border"],
                lightcolor=p["surface"], darkcolor=p["surface"], font=FONT_BOLD, relief="flat", padding=(8, 8))
    s.map("Treeview.Heading", background=[("active", p["surface2"])], foreground=[("active", p["text"])])

    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background=p["surface2"], troughcolor=p["surface"],
                    bordercolor=p["surface"], lightcolor=p["surface2"], darkcolor=p["surface2"],
                    arrowcolor=p["muted"], gripcount=0)
        s.map(f"{orient}.TScrollbar", background=[("active", p["border"])])

    s.configure("TPanedwindow", background=p["bg"])
    s.configure("Sash", sashthickness=6, gripcount=0, background=p["bg"], lightcolor=p["bg"], bordercolor=p["bg"])
    s.configure("TSeparator", background=p["border"])
    s.configure("TProgressbar", background=p["accent"], troughcolor=p["surface2"], bordercolor=p["border"],
                lightcolor=p["accent"], darkcolor=p["accent"])
    s.configure("Rail.TFrame", background=p["bg"])
    s.configure("Section.TLabel", font=head_font(15))
    s.configure("Eyebrow.TLabel", background=p["bg"], foreground=p["muted"], font=bold_font(8))
    s.configure("Logo.TLabel", background=p["accent"], foreground=p["accent_text"],
                font=head_font(16), padding=(10, 6))
    s.configure("Stat.TLabel", background=p["surface2"], foreground=p["text"],
                font=FONT_BOLD, padding=(14, 9))
    s.configure("Nav.TButton", background=p["bg"], foreground=p["muted"],
                bordercolor=p["bg"], lightcolor=p["bg"], darkcolor=p["bg"],
                anchor="w", padding=(14, 12), font=FONT_BOLD)
    s.map("Nav.TButton", background=[("selected", p["select"]), ("active", p["surface2"])],
          foreground=[("selected", p["accent"]), ("active", p["text"])],
          bordercolor=[("selected", p["select"]), ("active", p["surface2"])],
          lightcolor=[("selected", p["select"]), ("active", p["surface2"])],
          darkcolor=[("selected", p["select"]), ("active", p["surface2"])])
    s.configure("Workspace.TNotebook", background=p["surface"], borderwidth=0, tabmargins=0)
    s.layout("Workspace.TNotebook.Tab", [])
    s.configure("Kicker.TLabel", foreground=p["accent"], font=bold_font(8))
    s.configure("Steps.TNotebook", background=p["surface"], borderwidth=0, tabmargins=(4, 6, 4, 12))
    s.configure("Steps.TNotebook.Tab", padding=(14, 10), font=FONT_BOLD,
                background=p["surface"], foreground=p["muted"])
    s.map("Steps.TNotebook.Tab", background=[("selected", p["surface2"]), ("active", p["surface2"])],
          foreground=[("selected", p["accent"]), ("active", p["text"])])
    s.configure("Quiet.TButton", padding=(10, 6), borderwidth=0)
    # 3-12-2026 (auditoría 11, 12 y 15): «En curso» de la cabecera, aviso de Scripts y errores sin leer.
    s.configure("State.TLabel", background=p["bg"], foreground=p["text"], font=FONT_BOLD)
    s.configure("StateBusy.TLabel", background=p["bg"], foreground=p["accent"], font=FONT_BOLD)
    s.configure("StateHint.TLabel", background=p["bg"], foreground=p["muted"], font=(UI_FAMILY, 9))
    s.configure("Running.TLabel", foreground=p["accent"], font=FONT_BOLD)
    s.configure("Unread.TButton", foreground=p["danger"], font=FONT_BOLD, padding=(10, 6), borderwidth=0)
    s.configure("StopAll.TButton", foreground=p["danger"], font=FONT_BOLD, padding=(10, 2))
    return s
