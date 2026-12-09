"""Pestaña Control: teclas, texto, teclado del PC y ubicación de prueba.

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class ControlMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    def build_sync_tab(self):
        scroll = theme.ScrollTab(self.nb, "Control")
        self.scroll_tabs.append(scroll)
        tab = scroll.body
        self.sync_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(tab, text="Repetir en todos los teléfonos seleccionados", variable=self.sync_var
                        ).pack(anchor="w", padx=6, pady=(10, 4))
        self.pc_keys_var = tk.BooleanVar(value=self.cfg["pc_keyboard"])
        ttk.Checkbutton(tab, text="Escribir con el teclado del PC (clic en una pantalla y escribe)",
                        variable=self.pc_keys_var, command=self.toggle_pc_keys).pack(anchor="w", padx=6, pady=4)
        self.active_label = ttk.Label(tab, text="Teléfono activo: ninguno (toca una pantalla)")
        self.active_label.pack(anchor="w", padx=6, pady=4)

        keys = ttk.Frame(tab)
        keys.pack(fill="x", padx=4, pady=4)
        for i, (text, key) in enumerate((("Atrás", "atras"), ("Inicio", "inicio"), ("Recientes", "recientes"),
                                         ("Encender", "encender"), ("Vol +", "vol_mas"), ("Vol −", "vol_menos"))):
            ttk.Button(keys, text=text, command=lambda k=key: self.send_key(k)
                       ).grid(row=i // 3, column=i % 3, sticky="ew", padx=1, pady=1)
        keys.columnconfigure((0, 1, 2), weight=1)

        row = ttk.Frame(tab)
        row.pack(fill="x", padx=4, pady=6)
        self.text_entry = ttk.Entry(row)
        self.text_entry.pack(side="left", fill="x", expand=True)
        self.text_entry.bind("<Return>", lambda e: self.send_text())
        ttk.Button(row, text="Enviar texto", command=self.send_text).pack(side="left", padx=4)

        frame = ttk.LabelFrame(tab, text="Ubicación de prueba (solo apps propias)")
        frame.pack(fill="x", padx=6, pady=(4, 6))
        ttk.Label(frame, text="Paquete de tu app:").grid(row=0, column=0, sticky="w", padx=4)
        self.loc_package = ttk.Entry(frame)
        self.loc_package.grid(row=0, column=1, columnspan=3, sticky="ew", padx=4, pady=2)
        ttk.Label(frame, text="Latitud:").grid(row=1, column=0, sticky="w", padx=4)
        self.loc_lat = ttk.Entry(frame, width=12)
        self.loc_lat.grid(row=1, column=1, sticky="ew", padx=4, pady=2)
        ttk.Label(frame, text="Longitud:").grid(row=1, column=2, sticky="w", padx=4)
        self.loc_lng = ttk.Entry(frame, width=12)
        self.loc_lng.grid(row=1, column=3, sticky="ew", padx=4, pady=2)
        button = ttk.Button(frame, text="Enviar a los seleccionados", command=self.send_test_location)
        button.grid(row=2, column=0, columnspan=4, sticky="ew", padx=4, pady=4)
        self.watch_target(button, "Enviar a los seleccionados")
        ttk.Label(frame, text="No cambia el GPS del teléfono: solo la recibe tu app si tiene el receptor de "
                  "docs/ubicacion_de_prueba.md (versión de depuración).", style="Hint.TLabel", wraplength=380
                  ).grid(row=3, column=0, columnspan=4, sticky="w", padx=4, pady=(0, 4))
        frame.columnconfigure((1, 3), weight=1)

        help_text = ("En las pantallas de la derecha:\n"
                     "• Clic = tocar · mantener = pulsación larga · arrastrar = deslizar · rueda = desplazar\n"
                     "• Clic derecho o Ctrl+clic = seleccionar o quitar el teléfono\n"
                     "• Tras un clic, el teclado del PC escribe en él: Enter, Borrar, flechas, Tab, "
                     "Esc = atrás, Ctrl+V = pegar\n"
                     "• Clic en el nombre = verlo solo y en calidad alta (otro clic vuelve)\n"
                     "Borde naranja = teléfono activo · borde azul = seleccionado")
        ttk.Label(tab, text=help_text, style="Hint.TLabel", justify="left", wraplength=400
                  ).pack(anchor="w", padx=6, pady=8)

    # Teclas y texto: al teléfono activo y, si se repite, a los seleccionados

    def key_targets(self):
        if self.active:
            return self.gesture_targets(self.active)
        return self.selected()

    def send_key(self, key):
        targets = self.key_targets()
        if targets:
            self.bg(self.ctrl.key, targets, key, pool=self.key_pool)
            if self.recorder.active:
                self.recorder.key(key)
                self.update_rec_label()
        else:
            self.log("Toca primero una pantalla o selecciona teléfonos.")

    def send_text(self):
        text, targets = self.text_entry.get(), self.key_targets()
        if not text:
            return
        if not targets:
            self.log("Toca primero una pantalla o selecciona teléfonos.")
            return
        self.text_entry.delete(0, "end")
        self.bg(self.ctrl.text, targets, text, done=lambda r: self.log_results("Texto:", r), pool=self.key_pool)
        if self.recorder.active:
            self.recorder.text(text)
            self.update_rec_label()

    # Teclado del PC: con el foco en las pantallas, lo que se escribe va al teléfono activo (y a los
    # seleccionados si se repite). Las letras se juntan TYPE_FLUSH_MS y salen como un solo texto.

    def toggle_pc_keys(self):
        on = self.pc_keys_var.get()
        try:
            config.save({"pc_keyboard": on})
            self.cfg["pc_keyboard"] = on
        except (OSError, ValueError) as e:
            self.log(f"No se pudo guardar la opción en config.json: {e}")
        self.show_active()

    def on_pc_key(self, event):
        self.grid.flush_tap()  # el toque en el campo de texto tiene que llegar antes que lo escrito
        if not (self.pc_keys_var.get() and self.active):
            return None
        ctrl, alt = bool(event.state & 0x0004), bool(event.state & 0x20000)  # AltGr = Ctrl+Alt en Windows
        if ctrl and not alt:
            if event.keysym.lower() == "v":
                self.paste_to_phone()
            return "break"  # otros atajos (Ctrl+C, Ctrl+Z…) no se mandan
        code = PC_KEYS.get(event.keysym)
        if code:
            self.flush_typed()
            self.send_pc_key(code)
        elif event.char and event.char.isprintable():
            self.typed += event.char
            if self.type_after:
                self.root.after_cancel(self.type_after)
            self.type_after = self.root.after(TYPE_FLUSH_MS, self.flush_typed)
            if len(self.typed) >= 60:
                self.flush_typed()
        return "break"

    def paste_to_phone(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return  # el portapapeles no tiene texto
        self.typed += text
        self.flush_typed()

    def flush_typed(self):
        if self.type_after:
            self.root.after_cancel(self.type_after)
            self.type_after = None
        text, self.typed = self.typed, ""
        targets = self.key_targets()
        if not (text and targets):
            return
        # Lo que es ASCII sale siempre; las tildes y la ñ necesitan ADBKeyBoard, y si fallan no se lleva
        # por delante el resto del texto.
        for run in re.findall(r"[\x00-\x7f]+|[^\x00-\x7f]+", text):
            self.bg(self.ctrl.text, targets, run, done=self.typed_result, pool=self.key_pool)
        if self.recorder.active:
            self.recorder.text(text)
            self.update_rec_label()

    def send_pc_key(self, code):
        targets = self.key_targets()
        if not targets:
            return
        self.bg(self.ctrl.key, targets, str(code), pool=self.key_pool)
        if self.recorder.active:
            self.recorder.key(str(code))
            self.update_rec_label()

    def typed_result(self, results):
        errors = [str(r)[len("error: "):] for r in results.values() if str(r).startswith("error:")]
        if errors and time.time() - self.type_warned > 10:  # un aviso cada 10 s como mucho
            self.type_warned = time.time()
            self.log(f"⌨ No se pudo escribir en {len(errors)} teléfono(s): {errors[0]}")

    def send_test_location(self):
        package = self.loc_package.get().strip()
        lat, lng = self.loc_lat.get().strip().replace(",", "."), self.loc_lng.get().strip().replace(",", ".")
        serials = self.targets()
        if not (package and lat and lng):
            messagebox.showinfo("Login Control 3.0", "Escribe el paquete de tu app, la latitud y la longitud.")
            return
        if self.require(serials):
            self.bg(self.ctrl.test_location, serials, package, lat, lng,
                    done=lambda r: self.log_results(f"Ubicación de prueba {lat}, {lng} → {package}:", r))
