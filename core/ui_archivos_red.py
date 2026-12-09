"""Pestañas Archivos, Red y Consola.

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class ArchivosRedMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    def build_files_tab(self):
        scroll = theme.ScrollTab(self.nb, "Archivos")
        self.scroll_tabs.append(scroll)
        tab = scroll.body
        button = ttk.Button(tab, text="Instalar APK en los seleccionados…", command=self.install_apks)
        button.pack(fill="x", padx=6, pady=(10, 4))
        self.watch_target(button, "Instalar APK en los seleccionados…")

        frame = ttk.LabelFrame(tab, text="Enviar archivos")
        frame.pack(fill="x", padx=6, pady=8)
        ttk.Label(frame, text="Carpeta en el teléfono:").pack(anchor="w", padx=4)
        self.remote_dir = ttk.Entry(frame)
        self.remote_dir.insert(0, self.cfg["remote_dir"])
        self.remote_dir.pack(fill="x", padx=4, pady=2)
        button = ttk.Button(frame, text="Elegir archivos y enviar…", command=self.push_files)
        button.pack(fill="x", padx=4, pady=4)
        self.watch_target(button, "Elegir archivos y enviar…")

        frame = ttk.LabelFrame(tab, text="Abrir una app")
        frame.pack(fill="x", padx=6, pady=8)
        ttk.Label(frame, text="Paquete (ej. com.android.chrome):").pack(anchor="w", padx=4)
        self.package_entry = ttk.Entry(frame)
        self.package_entry.pack(fill="x", padx=4, pady=2)
        button = ttk.Button(frame, text="Abrir en los seleccionados", command=self.open_app)
        button.pack(fill="x", padx=4, pady=4)
        self.watch_target(button, "Abrir en los seleccionados")

    def build_console_tab(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="Consola")
        row = ttk.Frame(tab)
        row.pack(fill="x", padx=4, pady=6)
        ttk.Label(row, text="adb").pack(side="left")
        self.console_entry = ttk.Entry(row, font=("Consolas", 10))
        self.console_entry.pack(side="left", fill="x", expand=True, padx=4)
        self.console_entry.bind("<Return>", lambda e: self.run_console())
        self.console_button = ttk.Button(row, text="Ejecutar", command=self.run_console)
        self.console_button.pack(side="left")
        self.console_out = tk.Text(tab, wrap="none", font=("Consolas", 9), width=50, height=6)
        self.console_out.pack(fill="both", expand=True, padx=4, pady=4)
        ttk.Label(tab, text="Va a los teléfonos seleccionados. Sin selección corre una vez, sin -s "
                  "(sirve para devices, connect…).", style="Hint.TLabel", wraplength=400).pack(anchor="w", padx=6)

    def build_network_tab(self):
        scroll = theme.ScrollTab(self.nb, "Red")
        self.scroll_tabs.append(scroll)
        tab = scroll.body
        frame = ttk.LabelFrame(tab, text="Internet por USB (gnirehtet)")
        frame.pack(fill="x", padx=4, pady=6)
        self.usb_internet_var = tk.BooleanVar(value=bool(self.cfg["usb_internet"]))
        ttk.Label(frame, style="Hint.TLabel", wraplength=400, justify="left",
                  text="Los teléfonos navegan con el internet de este PC por el mismo cable USB. "
                       "Todo lo necesario va en la carpeta tools\\gnirehtet.").pack(anchor="w", pady=(0, 6))
        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Button(row, text="🌐  Conectar internet por USB", style="Accent.TButton",
                   command=self.connect_usb_internet).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Volver a Wi-Fi", command=self.back_to_wifi).pack(side="left", padx=(6, 0))
        self.usb_wifi_off_var = tk.BooleanVar(value=bool(self.cfg["usb_internet_wifi_off"]))
        ttk.Checkbutton(frame, text="Apagar el Wi-Fi de los teléfonos (todo el tráfico sale por el cable)",
                        variable=self.usb_wifi_off_var, command=self.toggle_usb_wifi_off).pack(anchor="w", pady=(6, 0))
        self.usb_internet_label = ttk.Label(frame, style="Hint.TLabel", wraplength=400, justify="left")
        self.usb_internet_label.pack(anchor="w", pady=5)
        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Button(row, text="Comprobar internet", command=self.check_usb_internet).pack(side="left")
        ttk.Button(row, text="Reintentar conexión USB",
                   command=lambda: self.update_usb_internet(force=True)).pack(side="left", padx=(6, 0))
        row = ttk.Frame(tab)
        row.pack(fill="x", padx=4, pady=6)
        ttk.Button(row, text=f"Escanear red (puerto {self.cfg['wifi_port']})", command=self.scan_network
                   ).pack(side="left")
        ttk.Button(row, text="Buscar por mDNS", command=self.scan_mdns).pack(side="left", padx=4)
        self.net_label = ttk.Label(tab, text="")
        self.net_label.pack(anchor="w", padx=6)
        self.net_list = tk.Listbox(tab, selectmode="extended", height=5)
        self.net_list.pack(fill="both", expand=True, padx=4, pady=4)
        ttk.Button(tab, text="Conectar a los marcados", command=self.connect_marked).pack(fill="x", padx=4)

        frame = ttk.LabelFrame(tab, text="Conectar a mano")
        frame.pack(fill="x", padx=4, pady=6)
        self.manual_entry = ttk.Entry(frame)
        self.manual_entry.insert(0, "192.168.1.50:5555")
        self.manual_entry.pack(side="left", fill="x", expand=True, padx=4, pady=4)
        ttk.Button(frame, text="Conectar", command=lambda: self.connect([self.manual_entry.get().strip()])
                   ).pack(side="left", padx=4)

        frame = ttk.LabelFrame(tab, text="Emparejar (Android 11+, depuración inalámbrica)")
        frame.pack(fill="x", padx=4, pady=6)
        ttk.Label(frame, text="IP:puerto de emparejamiento").grid(row=0, column=0, sticky="w", padx=4)
        ttk.Label(frame, text="Código").grid(row=0, column=1, sticky="w", padx=4)
        self.pair_addr = ttk.Entry(frame)
        self.pair_code = ttk.Entry(frame, width=10)
        self.pair_addr.grid(row=1, column=0, sticky="ew", padx=4, pady=2)
        self.pair_code.grid(row=1, column=1, sticky="ew", padx=4, pady=2)
        ttk.Button(frame, text="Emparejar", command=self.pair).grid(row=1, column=2, padx=4)
        frame.columnconfigure(0, weight=1)
        ttk.Label(tab, text="Usa ADB por Wi-Fi solo en una red de confianza: el tráfico de ADB no va cifrado.",
                  style="Hint.TLabel", wraplength=400).pack(anchor="w", padx=6, pady=(0, 6))
        self.show_usb_state()

    # Archivos y apps

    def install_apks(self):
        serials = self.targets()
        if not self.require(serials):
            return
        for apk in filedialog.askopenfilenames(title="APK a instalar", filetypes=[("APK", "*.apk")]):
            self.log(f"Instalando {os.path.basename(apk)} en {len(serials)} teléfono(s)…")
            self.bg(self.ctrl.install, serials, apk,
                    done=lambda r, a=apk: self.log_results(f"Instalación de {os.path.basename(a)}:", r),
                    pool=self.transfer_pool)

    def push_files(self):
        serials = self.targets()
        if not self.require(serials):
            return
        remote = self.remote_dir.get().strip() or self.cfg["remote_dir"]
        for path in filedialog.askopenfilenames(title="Archivos a enviar"):
            self.log(f"Enviando {os.path.basename(path)} a {remote}…")
            self.bg(self.ctrl.push, serials, path, remote,
                    done=lambda r, p=path: self.log_results(f"Envío de {os.path.basename(p)}:", r),
                    pool=self.transfer_pool)

    def open_app(self):
        package = self.package_entry.get().strip()
        serials = self.targets()
        if package and self.require(serials):
            self.bg(self.ctrl.open_app, serials, package, done=lambda r: self.log_results(f"Abrir {package}:", r))
            if self.recorder.active:
                self.recorder.app(package)
                self.update_rec_label()

    # Consola

    def run_console(self):
        line = self.console_entry.get().strip()
        if not line:
            return
        serials = self.selected()

        def show(results):
            self.console_out.insert("end", f"> adb {line}\n")
            for serial, out in results.items():
                if len(results) > 1 or serial != "(global)":
                    self.console_out.insert("end", f"── {self.ctrl.label(serial)}\n")
                self.console_out.insert("end", f"{out}\n")
            self.console_out.insert("end", "\n")
            self.console_out.see("end")
        self.bg(self.ctrl.command, serials, line, done=show)

    # Red

    def scan_network(self):
        self.net_label.config(text="Escaneando la red…")

        def show(result):
            me, found = result
            self.net_label.config(text=f"Este PC: {me} · {len(found)} con el puerto {self.cfg['wifi_port']} abierto")
            self.net_list.delete(0, "end")
            for ip in found:
                self.net_list.insert("end", f"{ip}:{self.cfg['wifi_port']}")
        self.bg(netscan.scan, self.cfg["wifi_port"], done=show)

    def scan_mdns(self):
        def show(services):
            self.net_label.config(text=f"mDNS: {len(services)} servicio(s)")
            self.net_list.delete(0, "end")
            for name, addr in services:
                self.net_list.insert("end", f"{addr}    {name}")
        self.bg(self.ctrl.adb.mdns_services, done=show)

    def connect_marked(self):
        self.connect([self.net_list.get(i).split()[0] for i in self.net_list.curselection()])

    def connect(self, addresses):
        for addr in filter(None, addresses):
            self.bg(self.ctrl.adb.connect, addr, done=self.log)

    def pair(self):
        addr, code = self.pair_addr.get().strip(), self.pair_code.get().strip()
        if addr and code:
            self.bg(self.ctrl.adb.pair, addr, code, done=self.log)
