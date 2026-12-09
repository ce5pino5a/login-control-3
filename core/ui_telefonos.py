"""Pestaña Teléfonos: lista, selección, nombres, grupos, capturas, Wi-Fi y reinicio de adb.

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class TelefonosMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    def build_devices_tab(self):
        outer = ttk.Frame(self.nb)
        self.nb.add(outer, text="Teléfonos")
        self.device_views = ttk.Notebook(outer, style="Steps.TNotebook")
        self.device_views.pack(fill="both", expand=True, padx=4, pady=6)
        scroll = theme.ScrollTab(self.device_views, "Dispositivos")
        self.scroll_tabs.append(scroll)
        groups_scroll = theme.ScrollTab(self.device_views, "Grupos")
        self.scroll_tabs.append(groups_scroll)
        tab = scroll.body
        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=(6, 0))
        self.servers_label = ttk.Label(row, text="Buscando teléfonos…", wraplength=300, justify="left")
        self.servers_label.pack(side="left", anchor="w")
        # Si adb se cuelga no aparece ningún teléfono: este botón lo reinicia (también lo hace solo en ~30 s).
        self.restart_adb_button = ttk.Button(row, text="↻ Reiniciar ADB", style="Quiet.TButton",
                                             command=self.restart_adb)
        self.restart_adb_button.pack(side="right")
        self.authorization_hint = ttk.Label(
            tab, text="En los teléfonos pendientes, desbloquea la pantalla y acepta «Permitir depuración USB».",
            style="Hint.TLabel", wraplength=395, justify="left")
        cols = ("modelo", "conexion", "estado", "grupo")
        device_table = ttk.Frame(tab)
        device_table.pack(fill="x", padx=4, pady=4)
        self.tree = ttk.Treeview(device_table, columns=cols, selectmode="extended", height=5)
        self.tree.heading("#0", text="Teléfono")
        self.tree.column("#0", width=195, minwidth=145)
        for col, title, width in zip(cols, ("Modelo", "Conexión", "Estado", "Grupos"), (78, 62, 105, 70)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="w")
        bar = ttk.Scrollbar(device_table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.grid.on_selection(), add="+")
        self.tree.bind("<F2>", lambda e: self.rename_phone())
        self.tree.bind("<Double-1>", self.rename_phone_from_row)
        self.device_identity = ttk.Label(tab, text="Doble clic o F2 para cambiar el nombre.",
                                         style="Hint.TLabel", wraplength=460)
        self.device_identity.pack(anchor="w", padx=6, pady=(0, 6))
        ttk.Button(tab, text="Cambiar nombre…", command=self.rename_phone).pack(anchor="w", padx=6, pady=(0, 8))
        ttk.Checkbutton(tab, text="Zoom adaptativo: los seleccionados se ven en grande",
                        variable=self.zoom_var, command=self.toggle_zoom).pack(anchor="w", padx=6, pady=(0, 4))

        buttons = [
            ("Seleccionar todos", lambda: self.tree.selection_set(self.tree.get_children())),
            ("Quitar selección", lambda: self.tree.selection_remove(self.tree.selection())),
            ("Ver pantallas", lambda: self.start_screens(self.targets())),
            ("Ocultar pantallas", self.hide_screens),
            ("Captura al PC", self.capture_selected),
            ("Abrir carpeta de capturas", self.open_captures),
            ("Activar ADB por Wi-Fi", self.wifi_selected),
            ("Desconectar Wi-Fi", self.disconnect_selected),
        ]
        grid = ttk.LabelFrame(tab, text="Acciones del dispositivo")
        grid.pack(fill="x", padx=6, pady=(8, 8))
        for i, (text, cmd) in enumerate(buttons):
            button = ttk.Button(grid, text=text, command=cmd,
                                style="Accent.TButton" if text == "Ver pantallas" else "TButton")
            button.grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
            self.watch_target(button, text)
        grid.columnconfigure((0, 1), weight=1)
        self.target_hint = ttk.Label(tab, text="Sin selección, los botones actúan sobre todos los teléfonos.",
                                     style="Hint.TLabel", wraplength=430, justify="left")
        self.target_hint.pack(anchor="w", padx=6, pady=(0, 6))

        ttk.Label(groups_scroll.body, text="Organiza tu equipo", style="Section.TLabel").pack(anchor="w", padx=12, pady=(16, 6))
        ttk.Label(groups_scroll.body, text="Crea grupos para seleccionar varios teléfonos de una sola vez.",
                  style="Hint.TLabel", wraplength=420).pack(anchor="w", padx=12, pady=(0, 16))
        frame = ttk.LabelFrame(groups_scroll.body, text="Tus grupos")
        frame.pack(fill="x", padx=8, pady=(0, 8))
        row = ttk.Frame(frame)
        row.pack(fill="x", padx=4, pady=4)
        self.group_combo = ttk.Combobox(row, state="readonly")
        self.group_combo.pack(side="left", fill="x", expand=True)
        self.group_combo.bind("<<ComboboxSelected>>", lambda e: self.show_group_info())
        ttk.Button(row, text="Seleccionar grupo", command=self.select_group).pack(side="left", padx=(4, 0))
        self.group_info = ttk.Label(frame, text="", style="Hint.TLabel")
        self.group_info.pack(anchor="w", padx=6)
        buttons = [
            ("Nuevo con la selección…", self.new_group),
            ("Añadir seleccionados", self.add_to_group),
            ("Quitar seleccionados", self.remove_from_group),
            ("Renombrar…", self.rename_group),
            ("Borrar grupo", self.delete_group),
        ]
        grid = ttk.Frame(frame)
        grid.pack(fill="x", padx=2, pady=4)
        for i, (text, cmd) in enumerate(buttons):
            ttk.Button(grid, text=text, command=cmd).grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
        grid.columnconfigure((0, 1, 2), weight=1)

    def restart_adb(self):
        """Botón Reiniciar ADB: cierra el servidor adb (aunque esté colgado) y abre uno nuevo."""
        self.restart_adb_button.state(["disabled"])
        self.servers_label.config(text="Reiniciando el servidor adb…")
        self.log("Reiniciando el servidor adb; las pantallas vuelven en unos segundos.")

        def done(port):
            self.restart_adb_button.state(["!disabled"])
            self.log(f"Servidor adb reiniciado en el puerto {port}.")

        def fail(error):
            self.restart_adb_button.state(["!disabled"])
            self.servers_label.config(text=f"No se pudo reiniciar adb: {error}")

        self.bg(self.ctrl.restart_adb, done=done, fail=fail)

    def selected(self):
        ready = set(self.ctrl.ready())
        return [s for s in self.tree.selection() if s in ready]

    def targets(self):
        """Seleccionados, o todos los conectados si no hay selección."""
        return self.selected() or self.ctrl.ready()

    def require(self, serials):
        if not serials:
            messagebox.showinfo("Login Control 3.0", "No hay teléfonos conectados y autorizados.")
        return bool(serials)

    def toggle_selection(self, serial):
        if not self.tree.exists(serial):
            return
        if serial in self.tree.selection():
            self.tree.selection_remove(serial)
        else:
            self.tree.selection_add(serial)

    def show_device_identity(self):
        serials = self.tree.selection()
        if len(serials) == 1:
            serial = serials[0]
            text = f"Serie: {serial}  ·  Doble clic o F2 para cambiar el nombre."
        else:
            text = "Selecciona un teléfono y usa Cambiar nombre, doble clic o F2."
        self.device_identity.config(text=text)

    def rename_phone_from_row(self, event):
        serial = self.tree.identify_row(event.y)
        if serial:
            self.tree.selection_set(serial)
            self.rename_phone()
        return "break"

    def rename_phone(self):
        serials = self.tree.selection()
        if len(serials) != 1:
            messagebox.showinfo("Nombre del teléfono", "Selecciona un solo teléfono para cambiar su nombre.", parent=self.root)
            return
        serial = serials[0]
        name = simpledialog.askstring("Nombre del teléfono",
                                      f"Nombre para {serial}:\n\nDéjalo vacío para volver a mostrar su serie.",
                                      initialvalue=self.ctrl.custom_name(serial), parent=self.root)
        if name is None:
            return
        try:
            self.ctrl.set_device_name(serial, name)
        except (OSError, ValueError) as e:
            messagebox.showerror("Nombre del teléfono", f"No se pudo guardar el nombre: {e}", parent=self.root)
            return
        self.update_devices(list(self.ctrl.devices.values()))
        self.grid.layout()
        self.show_active()
        self.log(f"Nombre guardado: {self.ctrl.label(serial)}")

    def update_devices(self, devices):
        present = {d.serial for d in devices}
        for iid in self.tree.get_children():
            if iid not in present:
                self.tree.delete(iid)
        for d in sorted(devices, key=lambda d: (d.model, d.serial)):
            values = (d.model, d.transport, ADB_STATES.get(d.state, d.state), self.groups_text(d.serial))
            text = self.ctrl.custom_name(d.serial) or d.serial
            if self.tree.exists(d.serial):
                self.tree.item(d.serial, text=text, values=values)
            else:
                self.tree.insert("", "end", iid=d.serial, text=text, values=values)
        ready = self.ctrl.ready()
        states = {}
        for d in devices:
            states[d.state] = states.get(d.state, 0) + 1
        summary = " · ".join(f"{n} {ADB_STATES.get(s, s).lower()}" for s, n in states.items()) or "ninguno"
        text = f"Teléfonos: {summary} · servidores adb {self.ctrl.servers_text()}"
        if self.ctrl._hung_checks:
            text += " · adb no responde: se reiniciará solo, o pulsa «Reiniciar ADB»"
        self.servers_label.config(text=text)
        if states.get("unauthorized"):
            if not self.authorization_hint.winfo_manager():
                self.authorization_hint.pack(anchor="w", fill="x", padx=6, pady=(4, 6), after=self.servers_label)
        else:
            self.authorization_hint.pack_forget()
        self.show_group_info()
        self.update_usb_internet()
        self.keep_rotation_locked(ready)

        streams = self.ctrl.streams
        for serial in streams.snapshot():
            if serial not in ready:
                streams.stop(serial)
        if self.cfg["auto_start_screens"] and streams.available:
            waiting = [s for s in sorted(ready, key=self.ctrl.label)
                       if s not in self.hidden and not streams.running(s)]
            for serial in waiting[:AUTO_START_BATCH]:
                streams.start(serial)
        if self.active and self.active not in ready:
            self.set_active("")
        self.grid.set_serials([s for s in sorted(ready, key=self.ctrl.label) if streams.running(s)])
        streams.rebalance()
        self.show_quality()

    # Grupos: seleccionar un grupo marca sus teléfonos, y los demás botones actúan sobre ellos

    def groups_text(self, serial):
        return ", ".join(self.group_store.of(serial))

    def refresh_groups(self, select=None):
        names = self.group_store.names()
        current = select or self.group_combo.get()
        self.group_combo["values"] = names
        self.group_combo.set(current if current in names else (names[0] if names else ""))
        for iid in self.tree.get_children():
            self.tree.set(iid, "grupo", self.groups_text(iid))
        self.show_group_info()

    def show_group_info(self):
        name = self.group_combo.get()
        if not name:
            text = "Sin grupos: selecciona teléfonos y pulsa «Nuevo con la selección…»."
        else:
            members = self.group_store.members(name)
            ready = set(self.ctrl.ready())
            text = f"{len(members)} teléfono(s) en el grupo · {sum(s in ready for s in members)} conectado(s)"
        self.group_info.config(text=text)

    def current_group(self):
        name = self.group_combo.get()
        if not name:
            messagebox.showinfo("Login Control 3.0", "Crea primero un grupo con «Nuevo con la selección…».")
        return name

    def selection_for_group(self):
        serials = list(self.tree.selection())
        if not serials:
            messagebox.showinfo("Login Control 3.0", "Selecciona primero teléfonos en la lista o con clic derecho "
                                "en las pantallas.")
        return serials

    def change_group(self, fn, *args, select=None):
        try:
            fn(*args)
        except (OSError, ValueError) as e:
            messagebox.showerror("Login Control 3.0", f"No se pudo guardar el grupo: {e}")
            return False
        self.refresh_groups(select=select)
        return True

    def select_group(self):
        name = self.current_group()
        if not name:
            return
        members = self.group_store.members(name)
        present = [s for s in members if self.tree.exists(s)]
        self.tree.selection_set(present)
        if present:
            self.log(f"Grupo '{name}': {len(present)} de {len(members)} teléfono(s) seleccionados.")
        else:
            self.log(f"Ningún teléfono del grupo '{name}' está conectado.")

    def new_group(self):
        serials = self.selection_for_group()
        if not serials:
            return
        while True:
            name = simpledialog.askstring("Nuevo grupo", f"{len(serials)} teléfono(s) seleccionados. "
                                          "Nombre del grupo:", parent=self.root)
            if name is None:
                return
            name = name.strip()
            if not name:
                continue
            if self.group_store.exists(name) and not messagebox.askyesno(
                    "Login Control 3.0", f"Ya existe un grupo '{name}'. ¿Reemplazarlo?"):
                continue
            break
        if self.change_group(self.group_store.put, name, serials, select=name):
            self.log(f"Grupo '{name}' guardado con {len(serials)} teléfono(s).")

    def add_to_group(self):
        name = self.current_group()
        serials = name and self.selection_for_group()
        if serials and self.change_group(self.group_store.add, name, serials, select=name):
            self.log(f"Añadidos {len(serials)} teléfono(s) al grupo '{name}'.")

    def remove_from_group(self):
        name = self.current_group()
        serials = name and self.selection_for_group()
        if serials and self.change_group(self.group_store.remove, name, serials, select=name):
            self.log(f"Quitados {len(serials)} teléfono(s) del grupo '{name}'.")

    def rename_group(self):
        old = self.current_group()
        if not old:
            return
        new = simpledialog.askstring("Renombrar grupo", "Nombre nuevo:", initialvalue=old, parent=self.root)
        new = (new or "").strip()
        if new and new != old:
            self.change_group(self.group_store.rename, old, new, select=new)

    def delete_group(self):
        name = self.current_group()
        if name and messagebox.askyesno("Login Control 3.0", f"¿Borrar el grupo '{name}'?\n\n"
                                        "Los teléfonos no se tocan: solo se olvida el grupo."):
            self.change_group(self.group_store.delete, name)

    # Capturas y Wi-Fi

    def capture_selected(self):
        serials = self.targets()
        if self.require(serials):
            self.bg(self.ctrl.save_screenshots, serials, done=lambda r: self.log_results("Capturas guardadas:", r))

    def open_captures(self):
        os.makedirs(self.cfg["capture_dir"], exist_ok=True)
        os.startfile(self.cfg["capture_dir"])

    def wifi_selected(self):
        serials = [s for s in self.selected() if self.ctrl.devices[s].transport == "usb"]
        if not serials:
            messagebox.showinfo("Login Control 3.0", "Selecciona teléfonos conectados por USB.")
            return
        self.log("Activando ADB por Wi-Fi… luego puedes desconectar el cable.")
        self.bg(self.ctrl.each, serials, self.ctrl.enable_wifi,
                done=lambda r: self.log_results("ADB por Wi-Fi:", r))

    def disconnect_selected(self):
        for s in [s for s in self.selected() if self.ctrl.devices[s].transport == "wifi"]:
            self.bg(self.ctrl.adb.disconnect, s, done=self.log)
