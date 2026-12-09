"""Login Control 3.0: una sola ventana para ver y manejar varios teléfonos con scrcpy y adb.

Uso: python app.py
"""
from core.ui_comun import *  # noqa: F401,F403  imports y constantes (antes aquí; auditoría 10)
from core import acceso
from core.ui_archivos_red import ArchivosRedMixin
from core.ui_claude import ClaudeMixin
from core.ui_control import ControlMixin
from core.ui_estado import IndicadoresMixin
from core.ui_macros import MacrosMixin
from core.ui_pantallas import PantallasMixin, ScreenGrid  # noqa: F401  (las pruebas usan app.ScreenGrid)
from core.ui_scripts import ScriptsTab
from core.ui_telefonos import TelefonosMixin
from core.ui_usb_rotacion import UsbRotacionMixin


# 3-12-2026 (auditoría 10): App se reparte en partes por área, cada una en core/ui_*.py, con el mismo código de antes.
# Aquí queda lo central: arranque, construcción de la ventana, cola de eventos, Registro y cierre.
class App(TelefonosMixin, ControlMixin, MacrosMixin, ClaudeMixin, ArchivosRedMixin, PantallasMixin, UsbRotacionMixin,
          IndicadoresMixin):
    def __init__(self, root):
        self.root = root
        self.cfg = config.load()
        if config.PROBLEMA:
            messagebox.showwarning("Login Control 3.0", f"No se pudo leer config.json: {config.PROBLEMA}\n"
                                   "Se empieza con los ajustes iniciales.")
        self.ctrl = Controller(self.cfg)
        self.usb_internet = UsbInternet(self.ctrl.adb)
        self.usb_internet_job = None
        self.usb_internet_busy = False
        self.usb_connected_here = False  # se pulsó «Conectar internet por USB» en esta sesión
        self.pool = ThreadPoolExecutor(8)
        # 3-12-2026: instalar APK y enviar archivos pueden tardar minutos: van aparte para no ocupar `pool`.
        self.transfer_pool = ThreadPoolExecutor(4)
        # Toques, teclas y texto: un solo hilo, para que entren a la cola de entrega en el orden en que
        # se hicieron (la cola ya los reparte con su pausa y sin que uno adelante a otro).
        self.key_pool = ThreadPoolExecutor(1)
        self.ctrl.notice = lambda text: self.events.put(("log", text))
        self.ctrl.delivery.on_error = lambda serial, e: self.events.put(
            ("log", f"No llegó una orden a {self.ctrl.label(serial)}: {e}"))
        self.typed = ""
        self.type_after = None
        self.type_warned = 0.0
        self.events = queue.Queue()
        self.pending_events = collections.deque()  # lo que no cupo en la vuelta anterior de pump()
        self.closing = False
        self.active = ""  # último teléfono tocado: destino de teclas y texto
        self.hidden = set()  # teléfonos cuya pantalla ocultó el usuario
        # Permisos de Claude, guardados (auditoría 21); «rutinas» = lanzar o programar rutinas de Scripts.
        self.perms = {"control": bool(self.cfg.get("claude_control", True)),
                      "admin": bool(self.cfg.get("claude_admin", False)),
                      "rutinas": bool(self.cfg.get("claude_rutinas", False))}
        # Auditoría 19: qué rutina, macro o tarea maneja cada teléfono; 22: adb no se reinicia solo mientras tanto.
        self.ocupacion = ocupacion.Ocupacion()
        self.ctrl.en_rutina = self.ocupacion.hay_alguno
        self.zoom_var = tk.BooleanVar(value=self.cfg["auto_zoom"])
        self.zoom_hd = set()  # destacados que ahora se espejan en calidad alta
        # 3-12-2026, auditoría 11-15 (solo interfaz): registro con filtro, última orden de Claude para «En curso»
        # y botones que dicen a cuántos teléfonos van.
        self.registro = registro.Registro()
        self.ultima_claude = None  # (datetime, texto)
        self.target_buttons = []  # [(botón, plantilla de TARGET_TEXTS)]

        # Macros: grabar gestos, guardarlos y reproducirlos; tareas que las lanzan a una hora.
        self.recorder = macros.Recorder()
        self.macro_store = macros.MacroStore(self.cfg["macro_dir"])
        self.player = macros.Player(self.ctrl, on_event=lambda text: self.events.put(("log", text)))
        self.player.verified = self.cfg["verified_macros"]
        self.player.ocupacion = self.ocupacion
        # Modo verificado al grabar: leer la pantalla antes de cada toque, en orden y de uno en uno.
        self.rec_pool = ThreadPoolExecutor(1)
        # Auditoría 25: tareas de Macros y Horarios de Scripts en un solo archivo (programacion.json).
        self.programacion = programacion.Archivo(self.cfg["programacion_file"], tareas_viejas=self.cfg["tasks_file"],
                                                 scripts_config=self.cfg["script_settings_file"])
        if self.programacion.problem:
            messagebox.showwarning("Login Control 3.0", f"Programación: {self.programacion.problem}")
        self.task_store = scheduler.TaskStore(self.cfg["tasks_file"], archivo=self.programacion)
        if self.task_store.problem:
            messagebox.showwarning("Login Control 3.0", f"No se pudo leer la lista de tareas: {self.task_store.problem}\n"
                                   "Se empieza con la lista vacía.")
        self.scheduler = scheduler.Scheduler(self.task_store, self.macro_store, self.player, self.ctrl.ready,
                                             on_event=lambda text: self.events.put(("log", text)),
                                             on_change=lambda: self.events.put(("tareas",)))
        self.scheduler.ocupacion = self.ocupacion
        self.group_store = groups.GroupStore(self.cfg["groups_file"])
        if self.group_store.problem:
            messagebox.showwarning("Login Control 3.0", f"No se pudo leer la lista de grupos: {self.group_store.problem}\n"
                                   "Se empieza con la lista vacía.")

        root.title("Login Control 3.0")
        theme.apply(root)
        root.geometry("1560x920+0+0")
        root.minsize(1120, 680)
        if os.name == "nt":
            root.state("zoomed")
        self.load_branding()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.report_callback_exception = self.on_tk_error
        threading.excepthook = self.on_thread_error
        self.build_ui()

        # 3-12-2026: Claude también lanza, sigue y programa la «Ronda completa» (core/ronda_claude.py).
        self.bridge = ClaudeBridge(self.ctrl, self.cfg["bridge_port"], self.perms,
                                   on_event=lambda text: self.events.put(("claude", text)),
                                   actions={"espejar": self.start_screens,
                                            **RondaClaude(self.scripts_tab).acciones()},
                                   ocupacion=self.ocupacion, notice=lambda text: self.events.put(("log", text)))
        try:
            self.bridge.start()
            self.bridge_label.config(text=f"API local para Claude: 127.0.0.1:{self.bridge.port} (con token)")
        except OSError as e:
            self.bridge_label.config(text=f"No se pudo abrir la API para Claude: {e}")

        # El asistente usa el mismo puente que el servidor MCP: mismos permisos y mismo registro.
        self.assistant = assistant.Assistant(self.bridge.dispatch,
                                             on_event=lambda kind, data: self.events.put(("asistente", kind, data)))
        key, source = assistant.load_api_key()
        if key:
            self.assistant.set_api_key(key)
        self.key_label.config(text=f"Clave: {source}")

        if not self.ctrl.streams.available:
            self.log(f"Sin video: {self.ctrl.streams.problem}. El control y lo demás sí funcionan.")
        if self.programacion.migrado:
            self.log(self.programacion.migrado)
        threading.Thread(target=self.poll_loop, daemon=True).start()
        self.scheduler.start()
        root.after(80, self.pump)
        root.after(EN_CURSO_MS, self.en_curso_timer)
        root.after(30_000, self.refresh_tasks_timer)
        root.after(USB_REPAIR_MS, self.usb_repair_timer)

    # Construcción de la interfaz

    def load_branding(self):
        self.brand_logo = None
        self.brand_wordmark = None
        self.brand_icons = []
        path = os.path.join(config.BASE_DIR, "assets", "logo.png")
        # 4-12-2026: logotipo contROL (isotipo + nombre) para la cabecera, del manual de marca.
        try:
            with Image.open(os.path.join(config.BASE_DIR, "assets", "logotipo.png")) as original:
                mark = original.convert("RGBA")
            height = 58
            self.brand_wordmark = ImageTk.PhotoImage(
                mark.resize((round(mark.width * height / mark.height), height), Image.Resampling.LANCZOS),
                master=self.root)
        except (OSError, tk.TclError):
            self.brand_wordmark = None
        try:
            with Image.open(path) as original:
                logo = original.convert("RGBA")
            self.brand_logo = ImageTk.PhotoImage(logo.resize((80, 80), Image.Resampling.LANCZOS), master=self.root)
            self.brand_icons = [ImageTk.PhotoImage(logo.resize((size, size), Image.Resampling.LANCZOS), master=self.root)
                                for size in (16, 32, 48, 64, 128, 256)]
            self.root.iconphoto(True, *self.brand_icons)
            icon = os.path.join(config.BASE_DIR, "assets", "logo.ico")
            if os.name == "nt" and os.path.isfile(icon):
                self.root.iconbitmap(icon)
        except (OSError, tk.TclError):
            # Permite abrir también una copia del programa sin los recursos gráficos.
            self.brand_logo = None

    def build_ui(self):
        top = ttk.Frame(self.root, style="Header.TFrame", padding=(22, 16))
        top.pack(fill="x")
        brand = ttk.Frame(top, style="Header.TFrame")
        if self.brand_wordmark is not None:
            # El logotipo ya lleva el isotipo y el nombre «contROL».
            brand.pack(side="left")
            ttk.Label(brand, image=self.brand_wordmark, style="Badge.TLabel").pack(anchor="w")
            ttk.Label(brand, text="LOGIN  ·  TU CENTRO DE CONTROL ANDROID",
                      style="Eyebrow.TLabel").pack(anchor="w", padx=(4, 0), pady=(4, 0))
        else:
            if self.brand_logo is not None:
                ttk.Label(top, image=self.brand_logo, style="Badge.TLabel").pack(side="left", padx=(0, 14))
            else:
                ttk.Label(top, text="LC", style="Logo.TLabel").pack(side="left", padx=(0, 14))
            brand.pack(side="left")
            ttk.Label(brand, text="Login Control", style="Title.TLabel").pack(anchor="w")
            ttk.Label(brand, text="TU CENTRO DE CONTROL ANDROID", style="Eyebrow.TLabel").pack(anchor="w", pady=(2, 0))
        # 3-12-2026 (auditoría 11): a la derecha del logo, dos filas: los botones de siempre y, debajo, «En curso».
        # La altura la marca el logo, así que la fila nueva no quita sitio a las pestañas ni a las pantallas.
        right = ttk.Frame(top, style="Header.TFrame")
        right.pack(side="left", fill="x", expand=True, padx=(28, 0))
        bar = ttk.Frame(right, style="Header.TFrame")
        bar.pack(fill="x")
        ttk.Button(bar, text="⚙  Configuración", command=self.open_settings).pack(side="right", padx=(16, 0))
        # Internet por USB con gnirehtet: un clic conecta, otro clic devuelve el Wi-Fi.
        self.usb_header_button = ttk.Button(bar, text="🌐  Internet por USB", command=self.toggle_usb_header)
        self.usb_header_button.pack(side="right", padx=(16, 0))
        # Bloqueo de rotación: un clic fija todos los teléfonos en vertical, otro devuelve la rotación automática.
        self.rotation_locked = bool(self.cfg.get("rotation_lock", True))
        self.rotation_done = set()  # teléfonos que ya recibieron el bloqueo en esta conexión
        self.rotation_button = ttk.Button(bar, command=self.toggle_rotation_lock)
        self.rotation_button.pack(side="right", padx=(16, 0))
        self.show_rotation_state()
        self.selection_badge = ttk.Label(bar, text="0 seleccionados", style="Stat.TLabel")
        self.selection_badge.pack(side="right", padx=(8, 0))
        self.connection_badge = ttk.Label(bar, text="0 conectados", style="Stat.TLabel")
        self.connection_badge.pack(side="right")
        # «En curso»: qué corre en toda la ventana, la última orden de Claude y un Detener que llama a las mismas
        # paradas de siempre (Scripts; macros y tareas).
        state = ttk.Frame(right, style="Header.TFrame")
        state.pack(fill="x", pady=(8, 0))
        self.stop_all_button = ttk.Button(state, text="■ Detener", style="StopAll.TButton",
                                          command=self.stop_everything, state="disabled")
        self.stop_all_button.pack(side="left", padx=(0, 12))
        self.en_curso_label = ttk.Label(state, text="Nada en curso", style="State.TLabel")
        self.en_curso_label.pack(side="left")
        self.claude_state_label = ttk.Label(state, text="", style="StateHint.TLabel")
        self.claude_state_label.pack(side="right", padx=(16, 0))
        ttk.Separator(self.root).pack(fill="x")

        workspace = ttk.Frame(self.root, style="App.TFrame")
        workspace.pack(fill="both", expand=True)
        rail = ttk.Frame(workspace, style="Rail.TFrame", width=190)
        rail.pack(side="left", fill="y", padx=(12, 0), pady=18)
        rail.pack_propagate(False)
        ttk.Label(rail, text="ESPACIO DE TRABAJO", style="Eyebrow.TLabel").pack(anchor="w", padx=12, pady=(2, 12))
        self.nav_frame = ttk.Frame(rail, style="Rail.TFrame")
        self.nav_frame.pack(fill="x")
        foot = ttk.Frame(rail, style="Rail.TFrame")
        foot.pack(side="bottom", fill="x", padx=12, pady=10)
        ttk.Label(foot, text="ANDROID  /  USB + WI-FI", style="Badge.TLabel").pack(anchor="w")
        ttk.Label(foot, text="Login Control 3.0", style="Eyebrow.TLabel").pack(anchor="w", pady=(5, 0))

        panes = ttk.PanedWindow(workspace, orient="horizontal")
        panes.pack(side="left", fill="both", expand=True, padx=(12, 18), pady=18)
        left = ttk.Frame(panes, width=max(self.cfg["panel_width"], 470))
        panes.add(left, weight=0)
        panel_head = ttk.Frame(left, padding=(18, 16))
        panel_head.pack(fill="x")
        self.section_title = ttk.Label(panel_head, text="Teléfonos", style="Section.TLabel")
        self.section_title.pack(anchor="w")
        self.section_hint = ttk.Label(panel_head, text="", style="Hint.TLabel", wraplength=420)
        self.section_hint.pack(anchor="w", pady=(5, 0))
        panel_head.bind("<Configure>", lambda e: self.section_hint.configure(wraplength=max(240, e.width - 36)))
        ttk.Separator(left).pack(fill="x", padx=16)

        # Crear el registro antes de cargar scripts: los errores de carga ya tienen dónde mostrarse.
        activity = ttk.Frame(left, padding=(14, 10))
        activity.pack(side="bottom", fill="x")
        activity_head = ttk.Frame(activity)
        activity_head.pack(fill="x", pady=(0, 6))
        ttk.Label(activity_head, text="REGISTRO DE ACTIVIDAD", style="Kicker.TLabel").pack(side="left")
        # 3-12-2026 (auditoría 15): visible desde el inicio, con filtro (Todo / Errores / Claude / Scripts) y
        # un aviso de errores sin leer que lleva a ellos. «Ocultar» lo pliega como antes.
        self.activity_toggle = ttk.Button(activity_head, text="Ocultar", style="Quiet.TButton", command=self.toggle_activity)
        self.activity_toggle.pack(side="right")
        self.log_filter = ttk.Combobox(activity_head, values=registro.FILTROS, state="readonly", width=8)
        self.log_filter.set(registro.FILTROS[0])
        self.log_filter.bind("<<ComboboxSelected>>", lambda e: self.render_log())
        self.log_filter.pack(side="right", padx=(6, 4))
        self.unread_button = ttk.Button(activity_head, style="Unread.TButton", command=self.show_errors)
        self.activity_body = ttk.Frame(activity)
        self.activity_body.pack(fill="x")
        self.log_text = tk.Text(self.activity_body, height=4, width=44, wrap="word", state="disabled", font=theme.MONO)
        self.log_text.tag_configure("error", foreground=theme.PALETTE["danger"])
        self.log_text.tag_configure("claude", foreground=theme.PALETTE["muted"])
        self.log_text.pack(fill="x")
        if not self.cfg.get("registro_visible", True):  # lo dejó oculto la última vez
            self.activity_body.pack_forget()
            self.activity_toggle.config(text="Mostrar")

        self.nb = ttk.Notebook(left, style="Workspace.TNotebook")
        self.scroll_tabs = []
        self.nb.pack(fill="both", expand=True, padx=10, pady=(8, 0))

        preview = ttk.Frame(panes, style="App.TFrame")
        panes.add(preview, weight=1)
        preview_head = ttk.Frame(preview, style="Header.TFrame", padding=(16, 12))
        preview_head.pack(fill="x")
        ttk.Label(preview_head, text="Vista de dispositivos", style="Title.TLabel", font=theme.head_font(13)).pack(side="left")
        self.quality_label = ttk.Label(preview_head, text="En espera", style="Badge.TLabel")
        self.quality_label.pack(side="right", padx=(12, 0))
        self.grid = ScreenGrid(preview, self)
        self.grid.build_pager(preview)
        self.grid.canvas.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        preview_hint = ttk.Label(preview, text="Clic para controlar  ·  Doble clic para agrandar  ·  "
                                 "Clic derecho para seleccionar  ·  Nombre para verlo solo",
                                 style="Badge.TLabel", wraplength=600)
        preview_hint.pack(padx=12, pady=(8, 12))
        preview.bind("<Configure>", lambda e: preview_hint.configure(wraplength=max(200, e.width - 28)))

        # 3-12-2026 (auditoría 16): navegación por uso, de 9 a 8 entradas: Teléfonos y Control · Scripts, Macros y
        # Claude (Permisos, Chat y Actividad juntos) · Archivos, Red y Consola.
        self.build_devices_tab()
        self.build_sync_tab()
        self.scripts_tab = ScriptsTab(self)
        self.watch_target(self.scripts_tab.run_button, "▶ Ejecutar")
        self.build_macros_tab()
        self.build_claude_section()
        self.build_files_tab()
        self.build_network_tab()
        self.build_console_tab()
        for scroll in self.scroll_tabs:
            scroll.bind_wheel()
        icons = ("◫", "⌘", "▶", "↻", "◈", "▤", "⌁", ">_")
        self.nav_buttons = {}
        for index, (tab, icon) in enumerate(zip(self.nb.tabs(), icons)):
            if index in (2, 5):
                ttk.Separator(self.nav_frame).pack(fill="x", padx=12, pady=(12, 8))
            button = ttk.Button(self.nav_frame, text=f"{icon}   {self.nb.tab(tab, 'text')}",
                                style="Nav.TButton", command=lambda t=tab: self.nb.select(t))
            button.pack(fill="x", pady=3, padx=(0, 8))
            self.nav_buttons[tab] = button
        self.nb.bind("<<NotebookTabChanged>>", self.on_workspace_tab)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.refresh_overview(), add="+")
        self.on_workspace_tab()
        self.refresh_overview()
        self.refresh_macros()
        self.refresh_tasks()
        self.refresh_groups()

    def on_workspace_tab(self, event=None):
        current = self.nb.select()
        title = self.nb.tab(current, "text")
        self.section_title.config(text=title)
        hints = {
            "Teléfonos": "Organiza tus dispositivos y elige con cuáles trabajar.",
            "Control": "Gestos, teclado y acciones para tus dispositivos.",
            "Macros": "Graba un recorrido y programa su reproducción.",
            "Scripts": "Elige una rutina, ajusta sus opciones y revisa los resultados.",
            "Archivos": "Instala aplicaciones y transfiere archivos.",
            "Consola": "Ejecuta órdenes ADB y consulta su salida.",
            "Red": "Descubre y conecta dispositivos por Wi-Fi.",
            "Claude": "Permisos, chat con Claude y registro de lo que hace (Claude Code y el chat).",
        }
        self.section_hint.config(text=hints.get(title, ""))
        for tab, button in self.nav_buttons.items():
            button.state(["selected"] if tab == current else ["!selected"])

    def refresh_overview(self):
        connected = len(self.ctrl.ready())
        chosen = len(self.selected())
        self.connection_badge.config(text=f"{connected} conectado{'s' if connected != 1 else ''}")
        self.selection_badge.config(text=f"{chosen} seleccionado{'s' if chosen != 1 else ''}")
        if hasattr(self, "device_identity"):
            self.show_device_identity()
        self.update_target_labels()

    # Hilos y cola de eventos

    def bg(self, fn, *args, done=None, pool=None, fail=None):
        """Corre fn en segundo plano (en pool, o en el general); done(resultado) vuelve al hilo de la interfaz.
        Si fn falla se llama fail(error), si se dio, además de anotarlo en el Registro."""
        def task():
            try:
                self.events.put(("done", done, fn(*args), None, fail))
            except Exception as e:
                self.events.put(("done", done, None, e, fail))
        (pool or self.pool).submit(task)

    def report_error(self, where, error):
        """Guarda el error completo en logs/errores.log y deja una línea en el Registro."""
        try:
            os.makedirs(os.path.dirname(ERROR_LOG), exist_ok=True)
            with open(ERROR_LOG, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {where}\n")
                f.write("".join(traceback.format_exception(type(error), error, error.__traceback__)) + "\n")
        except OSError:
            pass
        self.events.put(("log", f"Error interno al {where}: {error} (detalles en logs\\errores.log)"))

    def on_tk_error(self, exc_type, error, tb):
        self.report_error("responder a la ventana", error)

    def on_thread_error(self, args):
        if args.exc_type is not SystemExit:
            self.report_error(f"trabajar en segundo plano ({args.thread.name if args.thread else 'hilo'})",
                              args.exc_value)

    def pump(self):
        quedan = False
        try:
            quedan = self.pump_events()
        finally:
            # Siempre se vuelve a programar: si un evento falla, los siguientes se siguen atendiendo.
            if not self.closing:
                self.root.after(eventos.PRONTO_MS if quedan else 80, self.pump)

    def pump_events(self):
        """3-12-2026: por tramos (core/eventos.py), para que la ventana se siga redibujando con muchos
        teléfonos mandando progreso. Devuelve True si quedan eventos para la vuelta siguiente."""
        return eventos.atender(self.pending_events, self.events, self.handle_event,
                               lambda event, e: self.report_error(f"procesar el evento '{event[0]}'", e))

    def handle_event(self, event):
        kind = event[0]
        if kind == "done":
            _, done, result, error, fail = event if len(event) == 5 else (*event, None)
            if error:
                self.log(f"Error: {error}")
                if fail:
                    fail(error)
            elif done:
                done(result)
        elif kind == "log":
            self.log(event[1])
        elif kind == "adb_colgado":
            self.servers_label.config(text="El servidor adb no responde. Se reiniciará solo en unos segundos, "
                                           "o pulsa «Reiniciar ADB».")
            self.log(f"Aviso: {event[1]}")
        elif kind == "claude":
            self.append(self.claude_log, f"{datetime.now():%H:%M:%S}  {event[1]}")
            # Auditoría 11 y 15: también en «En curso» de la cabecera y en el Registro (filtro «Claude»).
            self.ultima_claude = (datetime.now(), event[1])
            self.log(f"Claude: {event[1]}", origen=registro.CLAUDE)
        elif kind == "devices":
            self.update_devices(event[1])
        elif kind == "script":
            self.scripts_tab.on_event(event[1], event[2])
        elif kind == "asistente":
            self.on_assistant_event(event[1], event[2])
        elif kind == "tareas":
            self.refresh_tasks()

    def poll_loop(self):
        while not self.closing:
            try:
                self.events.put(("devices", self.ctrl.refresh()))
            except AdbHung as e:
                self.events.put(("adb_colgado", str(e)))
            except Exception as e:
                self.events.put(("log", f"adb devices falló: {e}"))
            time.sleep(POLL_SECONDS)

    # Utilidades de la interfaz

    def append(self, widget, line, tags=()):
        widget.config(state="normal")
        widget.insert("end", line + "\n", tags)
        if int(widget.index("end-1c").split(".")[0]) > 1000:
            widget.delete("1.0", "200.0")
        widget.see("end")
        widget.config(state="disabled")

    def log(self, text, origen=registro.VENTANA):
        """Una línea al Registro. 3-12-2026 (auditoría 15): se guarda con su origen y si es un error, y solo se
        muestra si pasa el filtro elegido."""
        line = self.registro.anotar(f"{datetime.now():%H:%M:%S}", text, origen)
        log_filter = self.log_filter.get()
        if self.registro.pasa(line, log_filter):
            self.append(self.log_text, f"{line['hora']}  {line['texto']}", self.log_tags(line))
            if line["error"] and log_filter == "Errores" and self.activity_body.winfo_manager():
                self.registro.leidos()  # se está viendo justo ahora
        if line["error"]:
            self.show_unread()

    def log_results(self, title, results):
        self.log(title)
        for serial, out in results.items():
            first = str(out).strip().splitlines()[-1] if str(out).strip() else "ok"
            self.log(f"  {self.ctrl.label(serial)}: {first[:200]}")

    def on_close(self):
        if self.closing:
            return
        self.closing = True
        self.root.withdraw()  # la limpieza tarda unos segundos: que la ventana no parezca congelada
        self.scheduler.stop()
        self.scheduler.stop_all()
        self.player.stop_all()
        run = self.scripts_tab.run
        if run and run.activa:
            run.detener()
            # Dar tiempo a que el script anote su final en el historial (si no, queda "en curso").
            run.thread.join(timeout=8)
        self.bridge.stop()
        # Cerrar TODOS los túneles: internet por USB (gnirehtet) en cada teléfono y en el PC, y los
        # túneles adb de las pantallas y del lector de pantalla, también los que quedaron de otras veces.
        # Con adb colgado no se insiste con los teléfonos: solo se cierra lo del PC.
        reach = self.ctrl.adb.responsive()
        usb_closed = adb_closed = 0
        try:
            usb_closed = self.usb_internet.close(self.usb_serials(), reach_phones=reach)
        except Exception as e:
            self.report_error("cerrar los túneles de internet por USB", e)
        try:
            adb_closed = self.ctrl.close(reach_phones=reach)
        except Exception as e:
            self.report_error("cerrar los túneles adb", e)
        try:
            with open(os.path.join(config.BASE_DIR, "logs", "cierre.log"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  túneles cerrados: {usb_closed} de internet USB "
                        f"(Wi-Fi devuelto), {adb_closed} de adb (pantallas y lector)"
                        f"{'' if reach else ' · adb no respondía: solo se cerró lo del PC'}\n")
        except OSError:
            pass
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.transfer_pool.shutdown(wait=False, cancel_futures=True)
        self.rec_pool.shutdown(wait=False, cancel_futures=True)
        self.key_pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    if os.name == "nt":
        # Con escalado de Windows (125 %, 150 %) la ventana se vería borrosa y con menos píxeles por teléfono.
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    # 4-12-2026: contraseña para abrir (core/acceso.py). Hasta entrar no se conecta nada ni arranca nada.
    theme.apply(root)
    if not acceso.pedir(root):
        root.destroy()
        return
    try:
        App(root)
    except FileNotFoundError as e:
        root.withdraw()
        messagebox.showerror("Login Control 3.0", str(e))
        return
    root.mainloop()


if __name__ == "__main__":
    main()
