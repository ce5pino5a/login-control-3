"""Pestaña Macros: grabar, lista, reproducción, tareas programadas y la vista Programación (auditoría 17).

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class MacrosMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    def build_macros_tab(self):
        scroll = theme.ScrollTab(self.nb, "Macros")
        self.scroll_tabs.append(scroll)
        tab = scroll.body

        frame = ttk.LabelFrame(tab, text="Modo verificado")
        frame.pack(fill="x", padx=6, pady=(8, 4))
        self.verified_var = tk.BooleanVar(value=self.cfg["verified_macros"])
        ttk.Checkbutton(frame, text="Activado", variable=self.verified_var, command=self.toggle_verified
                        ).pack(anchor="w", padx=4)
        ttk.Label(frame, text="Al grabar guarda qué botón tocas. Al reproducir lo busca en cada teléfono, comprueba "
                  "cada paso y deja un informe con capturas de los que fallen. Es más lento. Desactivado, las "
                  "macros se graban y reproducen a ciegas, como siempre.",
                  style="Hint.TLabel", wraplength=390, justify="left").pack(anchor="w", padx=4, pady=(0, 4))

        frame = ttk.LabelFrame(tab, text="Grabar")
        frame.pack(fill="x", padx=6, pady=4)
        self.rec_label = ttk.Label(frame, text="Sin grabar")
        self.rec_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=4, pady=2)
        self.rec_button = ttk.Button(frame, text="● Grabar", command=self.toggle_recording)
        self.rec_button.grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(frame, text="Descartar", command=self.discard_recording).grid(row=1, column=1, sticky="ew",
                                                                                  padx=2, pady=2)
        frame.columnconfigure((0, 1), weight=1)
        ttk.Label(frame, text="Graba toques, deslizamientos, rueda, teclas, texto y abrir app, con sus pausas. "
                  "El texto queda guardado en la macro: no grabes contraseñas.",
                  style="Hint.TLabel", wraplength=390, justify="left"
                  ).grid(row=2, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 4))

        frame = ttk.LabelFrame(tab, text="Macros guardadas")
        frame.pack(fill="both", expand=True, padx=6, pady=4)
        self.macro_tree = ttk.Treeview(frame, columns=("pasos", "duracion"), height=4, selectmode="browse")
        self.macro_tree.heading("#0", text="Nombre")
        self.macro_tree.heading("pasos", text="Pasos")
        self.macro_tree.heading("duracion", text="Duración")
        self.macro_tree.column("#0", width=210)
        self.macro_tree.column("pasos", width=55, anchor="e")
        self.macro_tree.column("duracion", width=75, anchor="e")
        self.macro_tree.pack(fill="both", expand=True, padx=4, pady=4)
        self.macro_tree.bind("<Double-1>", lambda e: self.play_macro())

        row = ttk.Frame(frame)
        row.pack(fill="x", padx=4)
        ttk.Label(row, text="Repetir").pack(side="left")
        self.play_repeats = ttk.Spinbox(row, from_=1, to=10000, width=5)
        self.play_repeats.set(1)
        self.play_repeats.pack(side="left", padx=(2, 8))
        ttk.Label(row, text="pausa (s)").pack(side="left")
        self.play_pause = ttk.Spinbox(row, from_=0, to=3600, width=5)
        self.play_pause.set(5)
        self.play_pause.pack(side="left", padx=(2, 8))
        ttk.Label(row, text="velocidad").pack(side="left")
        self.play_speed = ttk.Combobox(row, values=("0.5", "1", "1.5", "2", "4"), width=4)
        self.play_speed.set("1")
        self.play_speed.pack(side="left", padx=2)

        buttons = [
            ("▶ Reproducir en seleccionados", self.play_macro),
            ("■ Detener todo", self.stop_playback),
            ("Renombrar…", self.rename_macro),
            ("Borrar", self.delete_macro),
            ("Abrir carpeta", self.open_macro_dir),
            ("Actualizar lista", self.refresh_macros),
        ]
        grid = ttk.Frame(frame)
        grid.pack(fill="x", padx=2, pady=4)
        for i, (text, cmd) in enumerate(buttons):
            button = ttk.Button(grid, text=text, command=cmd)
            button.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
            self.watch_target(button, text)
        grid.columnconfigure((0, 1), weight=1)

        frame = ttk.LabelFrame(tab, text="Tareas programadas")
        frame.pack(fill="both", expand=True, padx=6, pady=(4, 6))
        self.task_tree = ttk.Treeview(frame, columns=("hora", "dias", "rep", "estado"), height=4,
                                      selectmode="browse")
        for col, title, width, anchor in (("#0", "Tarea", 110, "w"), ("hora", "Hora", 45, "center"),
                                          ("dias", "Días", 70, "w"), ("rep", "Rep.", 35, "e"),
                                          ("estado", "Estado", 130, "w")):
            self.task_tree.heading(col, text=title)
            self.task_tree.column(col, width=width, anchor=anchor)
        self.task_tree.pack(fill="both", expand=True, padx=4, pady=4)
        self.task_tree.bind("<Double-1>", lambda e: self.edit_selected_task())

        buttons = [
            ("Nueva…", lambda: self.edit_task(None)),
            ("Editar…", self.edit_selected_task),
            ("Activar / pausar", self.toggle_task),
            ("Ejecutar ahora", self.run_task_now),
            ("Detener", self.stop_task),
            ("Borrar", self.delete_task),
        ]
        grid = ttk.Frame(frame)
        grid.pack(fill="x", padx=2, pady=(0, 4))
        for i, (text, cmd) in enumerate(buttons):
            ttk.Button(grid, text=text, command=cmd).grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
        grid.columnconfigure((0, 1, 2), weight=1)
        ttk.Button(frame, text="Ver toda la programación (Macros y Scripts)…", style="Quiet.TButton",
                   command=self.open_programacion).pack(anchor="w", padx=4, pady=(0, 2))
        ttk.Label(frame, text=f"Corren a su hora con la ventana abierta (margen de {scheduler.TOLERANCE_MINUTES} "
                  "min); si estaba cerrada, ese día se salta.",
                  style="Hint.TLabel", wraplength=390, justify="left").pack(anchor="w", padx=4, pady=(0, 4))

    def open_programacion(self):
        """Auditoría 17: tareas de Macros y Horarios de Scripts en una sola lista. Cada una se edita donde estaba
        (doble clic o «Editar…» abre su editor de siempre)."""
        if getattr(self, "programacion_win", None) is not None and self.programacion_win.winfo_exists():
            self.programacion_win.lift()
            self.refresh_programacion()
            return
        win = self.programacion_win = tk.Toplevel(self.root)
        win.title("Programación — Macros y Scripts")
        win.transient(self.root)
        win.geometry("1100x440")
        win.minsize(760, 300)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Hint.TLabel", wraplength=1060, justify="left",
                  text="Todo lo que corre solo, ordenado por la próxima vez. Corre a su hora con la ventana abierta. "
                  "Las tareas de Macros y los Horarios de Scripts se guardan juntos en programacion.json.").pack(anchor="w")
        tree = self.programacion_tree = ttk.Treeview(body, columns=("tipo", "que", "cuando", "proxima", "resultado"),
                                                     height=10, selectmode="browse")
        for col, title, width in (("#0", "Nombre", 200), ("tipo", "Tipo", 70), ("que", "Qué corre", 250),
                                  ("cuando", "Cuándo", 170), ("proxima", "Próxima", 150), ("resultado", "Último resultado", 230)):
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True, pady=8)
        tree.bind("<Double-1>", lambda e: self.edit_programacion())
        row = ttk.Frame(body)
        row.pack(fill="x", side="bottom", before=tree)  # los botones siempre a la vista, aunque la ventana sea baja
        ttk.Button(row, text="Editar…", command=self.edit_programacion).pack(side="left")
        ttk.Button(row, text="Abrir Macros", command=lambda: self.nb.select(self.nav_tab("Macros"))
                   ).pack(side="left", padx=6)
        ttk.Button(row, text="Abrir Horarios de Scripts", command=self.scripts_tab.open_schedules).pack(side="left")
        ttk.Button(row, text="Actualizar", command=self.refresh_programacion).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        self.refresh_programacion()

    def nav_tab(self, title):
        return next(t for t in self.nb.tabs() if self.nb.tab(t, "text") == title)

    def refresh_programacion(self):
        win = getattr(self, "programacion_win", None)
        if win is None or not win.winfo_exists():
            return
        tree = self.programacion_tree
        nombres = {os.path.basename(s.archivo): s.nombre for s in self.scripts_tab.scripts.values()
                   if getattr(s, "archivo", None)}
        tree.delete(*tree.get_children())
        for f in programacion.filas(self.task_store.all(), self.scripts_tab.store.tasks(), datetime.now(),
                                    lambda archivo: nombres.get(archivo, os.path.splitext(archivo)[0])):
            tree.insert("", "end", iid=f"{f['tipo']}:{f['id']}", text=f["nombre"],
                        values=(f["tipo"], f["que"], f["cuando"], f["proxima_texto"], f["resultado"]))

    def edit_programacion(self):
        sel = self.programacion_tree.selection()
        if not sel:
            return
        tipo, task_id = sel[0].split(":", 1)
        if tipo == "Macro":
            task = self.task_store.get(task_id)
            if task:
                self.edit_task(task)
        else:
            task = next((t for t in self.scripts_tab.store.tasks() if t["id"] == task_id), None)
            if task:
                self.scripts_tab.edit_schedule(task)

    # Macros: grabar

    def update_rec_label(self):
        if self.recorder.active:
            mode = " (verificado)" if self.verified_var.get() else ""
            self.rec_label.config(text=f"● Grabando{mode}: {self.recorder.count()} paso(s)", style="Recording.TLabel")
        else:
            self.rec_label.config(text="Sin grabar", style="TLabel")

    def toggle_recording(self):
        if not self.recorder.active:
            self.recorder.start()
            self.rec_button.config(text="■ Detener y guardar")
            self.root.title("Login Control 3.0 — ● grabando macro")
            self.update_rec_label()
            self.log("Grabando: lo que hagas en las pantallas queda en la macro.")
            return
        steps = self.recorder.stop()
        self.rec_button.config(text="● Grabar")
        self.root.title("Login Control 3.0")
        self.update_rec_label()
        if not steps:
            self.log("Grabación terminada sin pasos: no se guardó nada.")
            return
        if self.verified_var.get() and self.active:
            # Va por rec_pool: se lee cuando ya se hizo el último toque pendiente.
            self.log("Leyendo la pantalla final para comprobarla al reproducir…")
            self.bg(self.final_signature, self.active, done=lambda final: self.save_recording(steps, final),
                    pool=self.rec_pool)
        else:
            self.save_recording(steps, None)

    def final_signature(self, serial):
        time.sleep(1.5)  # que la app termine de reaccionar al último toque
        try:
            return verify.signature(self.ctrl.elements(serial))
        except Exception:
            return None  # sin huella final la macro igual se comprueba paso a paso

    def save_recording(self, steps, final):
        while True:
            name = simpledialog.askstring("Guardar macro", f"{len(steps)} paso(s) grabados. Nombre de la macro:",
                                          parent=self.root)
            if name is None:
                if messagebox.askyesno("Login Control 3.0", "¿Descartar la grabación?"):
                    return
                continue
            name = name.strip()
            if not name:
                continue
            if self.macro_store.exists(name) and not messagebox.askyesno(
                    "Login Control 3.0", f"Ya existe una macro '{name}'. ¿Reemplazarla?"):
                continue
            break
        try:
            macro = self.macro_store.save(name, steps, final)
        except (OSError, ValueError) as e:
            messagebox.showerror("Login Control 3.0", f"No se pudo guardar la macro: {e}")
            return
        checked = sum(1 for s in steps if s.get("objetivo"))
        extra = f", {checked} con botón comprobado" + (" y pantalla final" if final else "") \
            if macros.verified(macro) else ""
        self.log(f"Macro '{name}' guardada ({len(steps)} pasos{extra}).")
        self.refresh_macros(select=name)

    def toggle_verified(self):
        on = self.verified_var.get()
        self.player.verified = on
        try:
            config.save({"verified_macros": on})
            self.cfg["verified_macros"] = on
        except (OSError, ValueError) as e:
            self.log(f"No se pudo guardar la opción en config.json: {e}")
        self.update_rec_label()
        self.log("Modo verificado activado: las macros nuevas guardan qué botón tocas y las grabadas así se "
                 "comprueban paso a paso." if on else
                 "Modo verificado desactivado: las macros se graban y reproducen a ciegas.")

    def discard_recording(self):
        if self.recorder.active and messagebox.askyesno("Login Control 3.0", "¿Descartar la grabación en curso?"):
            self.recorder.discard()
            self.rec_button.config(text="● Grabar")
            self.root.title("Login Control 3.0")
            self.update_rec_label()
            self.log("Grabación descartada.")

    # Macros: lista y reproducción

    def refresh_macros(self, select=None):
        self.macro_tree.delete(*self.macro_tree.get_children())
        for name in self.macro_store.names():
            try:
                macro = self.macro_store.load(name)
                seconds = macros.duration(macro)
                values = (f"{len(macro['pasos'])}{' ✓' if macros.verified(macro) else ''}",
                          f"{seconds:.1f} s" if seconds < 60 else
                          f"{int(seconds // 60)} min {int(seconds % 60):02d} s")
            except (OSError, ValueError) as e:
                values = ("—", "dañada")
                self.log(f"Macro '{name}': {e}")
            self.macro_tree.insert("", "end", iid=name, text=name, values=values)
        if select and self.macro_tree.exists(select):
            self.macro_tree.selection_set(select)
            self.macro_tree.see(select)

    def selected_macro(self):
        sel = self.macro_tree.selection()
        return sel[0] if sel else None

    def play_options(self):
        try:
            repeats = int(self.play_repeats.get())
            pause = float(self.play_pause.get().replace(",", "."))
            speed = float(self.play_speed.get().replace(",", "."))
        except ValueError:
            raise ValueError("revisa repetir, pausa y velocidad: tienen que ser números")
        if repeats < 1 or pause < 0 or speed <= 0:
            raise ValueError("repetir empieza en 1, la pausa no puede ser negativa y la velocidad debe ser mayor que 0")
        return repeats, pause, speed

    def play_macro(self):
        name = self.selected_macro()
        if not name:
            messagebox.showinfo("Login Control 3.0", "Elige una macro de la lista.")
            return
        serials = self.targets()
        if not self.require(serials):
            return
        try:
            repeats, pause, speed = self.play_options()
            macro = self.macro_store.load(name)
            self.player.start(macro, serials, repeats, pause, speed)
        except (OSError, ValueError, RuntimeError) as e:  # RuntimeError: todos ocupados (auditoría 19)
            messagebox.showerror("Login Control 3.0", str(e))

    def stop_playback(self):
        self.player.stop_all()
        self.scheduler.stop_all()
        self.log("Deteniendo macros y tareas (paran después del paso en curso).")

    def rename_macro(self):
        old = self.selected_macro()
        if not old:
            return
        new = simpledialog.askstring("Renombrar macro", "Nombre nuevo:", initialvalue=old, parent=self.root)
        new = (new or "").strip()
        if not new or new == old:
            return
        if self.macro_store.exists(new):
            messagebox.showinfo("Login Control 3.0", f"Ya existe una macro '{new}'.")
            return
        try:
            self.macro_store.rename(old, new)
        except (OSError, ValueError) as e:
            messagebox.showerror("Login Control 3.0", f"No se pudo renombrar: {e}")
            return
        for task in self.task_store.all():
            if task["macro"] == old:
                self.task_store.update(task["id"], macro=new)
        self.refresh_macros(select=new)
        self.refresh_tasks()

    def delete_macro(self):
        name = self.selected_macro()
        if not name:
            return
        users = [t["nombre"] or t["macro"] for t in self.task_store.all() if t["macro"] == name]
        warning = f"\n\nLa usan {len(users)} tarea(s) programada(s), que darán error." if users else ""
        if messagebox.askyesno("Login Control 3.0", f"¿Borrar la macro '{name}'?{warning}"):
            try:
                self.macro_store.delete(name)
            except OSError as e:
                messagebox.showerror("Login Control 3.0", str(e))
            self.refresh_macros()

    def open_macro_dir(self):
        os.makedirs(self.cfg["macro_dir"], exist_ok=True)
        os.startfile(self.cfg["macro_dir"])

    # Tareas programadas

    def task_state(self, task, now):
        if task["id"] in self.scheduler.running:
            return "corriendo…"
        if not task["activa"]:
            return "pausada"
        nxt = scheduler.next_run(task, now)
        text = f"próx. {nxt:%d/%m %H:%M}" if nxt else ""
        if task["resultado"]:
            text += f" · {task['resultado']}" if text else task["resultado"]
        return text

    def refresh_tasks(self):
        self.refresh_programacion()  # auditoría 17: la vista conjunta, si está abierta
        selected = self.selected_task()
        self.task_tree.delete(*self.task_tree.get_children())
        now = datetime.now()
        for task in self.task_store.all():
            self.task_tree.insert("", "end", iid=task["id"], text=task["nombre"] or task["macro"],
                                  values=(task["hora"], scheduler.days_text(task["dias"]), task["repeticiones"],
                                          self.task_state(task, now)))
        if selected and self.task_tree.exists(selected["id"]):
            self.task_tree.selection_set(selected["id"])

    def refresh_tasks_timer(self):
        if not self.closing:
            self.refresh_tasks()
            self.root.after(30_000, self.refresh_tasks_timer)

    def selected_task(self):
        sel = self.task_tree.selection()
        return self.task_store.get(sel[0]) if sel else None

    def edit_selected_task(self):
        task = self.selected_task()
        if task:
            self.edit_task(task)
        else:
            messagebox.showinfo("Login Control 3.0", "Elige una tarea de la lista.")

    def edit_task(self, task):
        names = self.macro_store.names()
        if not names:
            messagebox.showinfo("Login Control 3.0", "Graba primero una macro.")
            return
        win = tk.Toplevel(self.root)
        win.title("Editar tarea" if task else "Nueva tarea")
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        task = dict(task) if task else None
        current = task or {}

        def row(r, text, widget):
            ttk.Label(body, text=text).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            widget.grid(row=r, column=1, sticky="ew", pady=3)

        name = ttk.Entry(body, width=32)
        name.insert(0, current.get("nombre", ""))
        row(0, "Nombre (opcional)", name)
        macro = ttk.Combobox(body, values=names, state="readonly")
        macro.set(current["macro"] if current.get("macro") in names else (self.selected_macro() or names[0]))
        row(1, "Macro", macro)
        hour = ttk.Entry(body, width=8)
        hour.insert(0, current.get("hora", "09:00"))
        row(2, "Hora (HH:MM)", hour)

        days_frame = ttk.Frame(body)
        day_vars = [tk.BooleanVar(value=i in current.get("dias", [])) for i in range(7)]
        for i, var in enumerate(day_vars):
            ttk.Checkbutton(days_frame, text=scheduler.DAY_NAMES[i], variable=var).pack(side="left")
        row(3, "Días", days_frame)
        ttk.Label(body, text="Sin días marcados = todos los días.", style="Hint.TLabel"
                  ).grid(row=4, column=1, sticky="w")

        reps = ttk.Spinbox(body, from_=1, to=10000, width=7)
        reps.set(current.get("repeticiones", 1))
        row(5, "Repeticiones", reps)
        pause = ttk.Spinbox(body, from_=0, to=3600, width=7)
        pause.set(current.get("pausa", 5))
        row(6, "Pausa entre repeticiones (s)", pause)
        speed = ttk.Combobox(body, values=("0.5", "1", "1.5", "2", "4"), width=6)
        speed.set(str(current.get("velocidad", 1.0)).rstrip("0").rstrip(".") or "1")
        row(7, "Velocidad", speed)

        serials = list(current.get("series") or self.selected())
        mode = tk.StringVar(value="lista" if current.get("series") else "todos")
        phones = ttk.Frame(body)
        ttk.Radiobutton(phones, text="Todos los conectados a esa hora", variable=mode, value="todos"
                        ).pack(anchor="w")
        list_radio = ttk.Radiobutton(phones, variable=mode, value="lista")
        list_radio.pack(anchor="w")

        def show_list():
            shown = ", ".join(s[-6:] for s in serials[:6]) + (" …" if len(serials) > 6 else "")
            list_radio.config(text=f"Estos {len(serials)}: {shown}" if serials else "Estos: ninguno elegido")

        def take_selection():
            serials[:] = self.selected()
            mode.set("lista" if serials else "todos")
            show_list()
        show_list()
        ttk.Button(phones, text="Usar la selección actual", command=take_selection).pack(anchor="w", pady=2)
        row(8, "Teléfonos", phones)

        active = tk.BooleanVar(value=current.get("activa", True))
        ttk.Checkbutton(body, text="Activa", variable=active).grid(row=9, column=1, sticky="w", pady=3)

        def save():
            try:
                h, m = scheduler.parse_time(hour.get())
                fields = {
                    "nombre": name.get().strip(), "macro": macro.get(), "hora": f"{h:02d}:{m:02d}",
                    "dias": [i for i, var in enumerate(day_vars) if var.get()],
                    "repeticiones": int(reps.get()), "pausa": float(pause.get().replace(",", ".")),
                    "velocidad": float(speed.get().replace(",", ".")),
                    "series": list(serials) if mode.get() == "lista" else [], "activa": active.get(),
                }
                if fields["velocidad"] <= 0:
                    raise ValueError("la velocidad debe ser mayor que 0")
                if mode.get() == "lista" and not serials:
                    raise ValueError("elige teléfonos o marca 'Todos los conectados'")
                if task:
                    if fields["hora"] != task["hora"] or fields["dias"] != task["dias"]:
                        fields["ultima"] = ""  # con otra hora puede volver a correr hoy
                    task.update(fields)
                    new = task
                else:
                    new = scheduler.new_task(**fields)
                self.task_store.put(new)
            except (OSError, ValueError) as e:
                messagebox.showerror("Login Control 3.0", str(e), parent=win)
                return
            win.destroy()
            self.refresh_tasks()

        buttons = ttk.Frame(body)
        buttons.grid(row=10, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Guardar", command=save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancelar", command=win.destroy).pack(side="left")
        win.bind("<Return>", lambda e: save())
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
        name.focus_set()

    def toggle_task(self):
        task = self.selected_task()
        if task:
            self.task_store.update(task["id"], activa=not task["activa"])
            self.refresh_tasks()

    def run_task_now(self):
        task = self.selected_task()
        if task:
            self.scheduler.run(task)
            self.refresh_tasks()

    def stop_task(self):
        task = self.selected_task()
        if task:
            self.scheduler.stop_task(task["id"])

    def delete_task(self):
        task = self.selected_task()
        if task and messagebox.askyesno("Login Control 3.0", f"¿Borrar la tarea '{task['nombre'] or task['macro']}'?"):
            self.scheduler.stop_task(task["id"])
            self.task_store.delete(task["id"])
            self.refresh_tasks()
