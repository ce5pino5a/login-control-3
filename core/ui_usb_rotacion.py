"""Botones de la cabecera: internet por USB, bloqueo de rotación y Configuración. La lógica está en core/usb_internet.py y core/controller.py; aquí solo el lado de la ventana.

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class UsbRotacionMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    # Bloqueo de rotación

    def show_rotation_state(self):
        on = self.rotation_locked
        self.rotation_button.config(text="🔒  Rotación bloqueada" if on else "🔄  Rotación libre",
                                    style="Accent.TButton" if on else "TButton")

    def toggle_rotation_lock(self):
        locked = not self.rotation_locked
        self.rotation_locked = locked
        try:
            config.save({"rotation_lock": locked})
        except (OSError, ValueError) as error:
            self.log(f"No se pudo guardar el bloqueo de rotación: {error}")
        self.cfg["rotation_lock"] = locked
        self.show_rotation_state()
        serials = self.ctrl.ready()
        self.rotation_done = set(serials) if locked else set()
        if serials:
            self.apply_rotation_lock(serials, locked)

    def apply_rotation_lock(self, serials, locked):
        action = "Bloqueando la rotación (vertical)" if locked else "Activando la rotación automática"
        self.log(f"{action} en {len(serials)} teléfono(s)…")

        def done(results):
            failed = [s for s, out in results.items() if str(out).startswith("error:")]
            self.rotation_done.difference_update(failed)
            ok = len(results) - len(failed)
            self.log(f"Rotación {'bloqueada' if locked else 'libre'} en {ok} de {len(results)} teléfono(s).")
            for s in failed:
                self.log(f"  {self.ctrl.label(s)}: {results[s]}")

        self.bg(self.ctrl.set_rotation_lock, serials, locked, done=done)

    def keep_rotation_locked(self, ready):
        """Con el bloqueo activo, lo aplica también a los teléfonos que se conectan o reconectan."""
        self.rotation_done.intersection_update(ready)
        if not self.rotation_locked:
            return
        new = [s for s in ready if s not in self.rotation_done]
        if new:
            self.rotation_done.update(new)
            self.apply_rotation_lock(new, True)

    # Internet por USB: botones

    def usb_serials(self):
        return sorted(s for s in self.ctrl.ready() if self.ctrl.devices[s].transport == "usb")

    def show_usb_state(self):
        on = self.usb_internet_var.get()
        self.usb_header_button.config(text="🌐  Internet USB: activo" if on else "🌐  Internet por USB",
                                      style="Accent.TButton" if on else "TButton")

    def toggle_usb_header(self):
        if self.usb_internet_var.get():
            if messagebox.askyesno("Internet por USB", "¿Volver a Wi-Fi?\n\nSe enciende el Wi-Fi de los teléfonos "
                                   "y se apaga el internet por USB.", parent=self.root):
                self.back_to_wifi()
        else:
            self.connect_usb_internet()

    def toggle_usb_wifi_off(self):
        value = self.usb_wifi_off_var.get()
        try:
            config.save({"usb_internet_wifi_off": value})
        except (OSError, ValueError) as error:
            self.log(f"No se pudo guardar la opción del Wi-Fi: {error}")
        self.cfg["usb_internet_wifi_off"] = value

    def _set_usb_enabled(self, enabled):
        try:
            config.save({"usb_internet": enabled})
        except (OSError, ValueError) as error:
            self.log(f"No se pudo guardar Internet por USB en config.json: {error}")
        self.cfg["usb_internet"] = enabled
        self.usb_internet_var.set(enabled)
        self.show_usb_state()

    def connect_usb_internet(self):
        """Un clic: puente gnirehtet, app en cada teléfono, VPN autorizada, Wi-Fi apagado y comprobación."""
        if self.usb_internet_busy:
            self.log("Internet por USB: ya hay una operación en curso, espera a que termine.")
            return
        serials = self.usb_serials()
        if not serials:
            messagebox.showinfo("Internet por USB", "No hay teléfonos USB conectados y autorizados.", parent=self.root)
            return
        self._set_usb_enabled(True)
        self.usb_connected_here = True
        wifi_off = self.usb_wifi_off_var.get()
        self.usb_internet_busy = True
        self.usb_internet_label.config(text=f"Conectando {len(serials)} teléfono(s) por USB…")
        self.log(f"Internet por USB: conectando {len(serials)} teléfono(s)…")
        usb = self.usb_internet

        def work():
            started = usb.reconcile(serials, True, force=True)
            ok = [s for s in serials if started.get(s) is None and s in usb.clients]
            if wifi_off and ok:
                usb.set_wifi(ok, False)
            time.sleep(3)  # el túnel tarda unos segundos en quedar listo
            checked = usb.check(ok) if ok else {}
            return started, checked

        def finished(result):
            self.usb_internet_busy = False
            self.usb_internet_job = (True, tuple(serials))
            self.report_usb_result(serials, *result)

        def failed(error):
            self.usb_internet_busy = False
            self.usb_internet_label.config(text=f"No se pudo conectar: {error}")

        self.bg(work, done=finished, fail=failed)

    def report_usb_result(self, serials, started, checked):
        working = [s for s in serials if s in checked and checked[s] is None]
        for serial in serials:
            problem = started.get(serial) or checked.get(serial)
            if problem:
                self.log(f"Internet por USB · {self.ctrl.label(serial)} · {problem}")
        text = f"{len(working)} de {len(serials)} teléfono(s) con internet por USB."
        if len(working) < len(serials):
            text += " Los demás están en el Registro: pulsa «Reintentar» o «Comprobar internet»."
        self.usb_internet_label.config(text=text)
        self.log("Internet por USB: " + text)

    def check_usb_internet(self):
        serials = self.usb_serials()
        if not serials:
            return
        self.usb_internet_label.config(text=f"Comprobando internet en {len(serials)} teléfono(s)…")
        self.bg(lambda: self.usb_internet.check(serials),
                done=lambda checked: self.report_usb_result(serials, {}, checked))

    def back_to_wifi(self):
        if self.usb_internet_busy:
            self.log("Internet por USB: ya hay una operación en curso, espera a que termine.")
            return
        serials = self.usb_serials()
        self._set_usb_enabled(False)
        self.usb_connected_here = False
        self.usb_internet_busy = True
        self.usb_internet_label.config(text="Volviendo a Wi-Fi…")
        usb = self.usb_internet

        def work():
            wifi = usb.set_wifi(serials, True) if serials else {}
            usb.reconcile(serials, False)
            return wifi

        def finished(wifi):
            self.usb_internet_busy = False
            self.usb_internet_job = (False, tuple(serials))
            errors = {s: e for s, e in wifi.items() if e}
            for serial, error in errors.items():
                self.log(f"Wi-Fi · {self.ctrl.label(serial)} · {error}")
            text = f"Wi-Fi encendido en {len(serials) - len(errors)} de {len(serials)} teléfono(s). Internet por USB apagado."
            self.usb_internet_label.config(text=text)
            self.log(text)

        def failed(error):
            self.usb_internet_busy = False
            self.usb_internet_label.config(text=f"No se pudo volver a Wi-Fi: {error}")

        self.bg(work, done=finished, fail=failed)

    def usb_repair_timer(self):
        """Con el internet USB activo, revisar los túneles y levantar los que se cayeron."""
        if self.closing:
            return
        self.root.after(USB_REPAIR_MS, self.usb_repair_timer)
        if not self.usb_internet_var.get() or self.usb_internet_busy or not self.usb_internet.clients:
            return
        self.usb_internet_busy = True

        def finished(result):
            self.usb_internet_busy = False
            for serial, error in result.items():
                state = "túnel caído, vuelto a conectar" if error is None else f"túnel caído, no se pudo reconectar: {error}"
                self.log(f"Internet por USB · {self.ctrl.label(serial)} · {state}")

        def failed(error):
            self.usb_internet_busy = False

        self.bg(self.usb_internet.repair, done=finished, fail=failed)

    def toggle_usb_internet(self):
        enabled = self.usb_internet_var.get()
        try:
            config.save({"usb_internet": enabled})
        except OSError as error:
            self.usb_internet_var.set(bool(self.cfg["usb_internet"]))
            self.log(f"No se pudo guardar Internet por USB: {error}")
            return
        self.cfg["usb_internet"] = enabled
        self.update_usb_internet(force=True)

    def update_usb_internet(self, force=False):
        enabled = self.usb_internet_var.get()
        serials = tuple(sorted(s for s in self.ctrl.ready() if self.ctrl.devices[s].transport == "usb"))
        job = (enabled, serials)
        if self.usb_internet_busy or (not force and job == self.usb_internet_job):
            return
        self.usb_internet_job = job
        if not enabled and not self.usb_internet.relay and not self.usb_internet.clients:
            self.usb_internet_label.config(text="Desactivado")
            return
        if enabled and not serials:
            self.usb_internet_label.config(text="Esperando teléfonos USB autorizados…")
        else:
            self.usb_internet_label.config(text="Actualizando conexión por USB…")
        self.usb_internet_busy = True

        # Solo tras pulsar «Conectar» en esta sesión: abrir la ventana nunca apaga el Wi-Fi por sorpresa.
        wifi_off = self.usb_wifi_off_var.get() and self.usb_connected_here

        def work():
            try:
                result = self.usb_internet.reconcile(serials, enabled, force)
                # Teléfonos que se conectan con el internet USB activo: también sin Wi-Fi.
                new = [s for s, error in result.items() if error is None and s not in self.usb_internet.wifi_off]
                if enabled and wifi_off and new:
                    self.usb_internet.set_wifi(new, False)
                return result
            except (RuntimeError, OSError) as error:
                return str(error)

        def finished(result):
            self.usb_internet_busy = False
            if isinstance(result, str):
                self.usb_internet_label.config(text=result)
            elif enabled and serials:
                errors = {serial: error for serial, error in result.items() if error}
                for serial, error in errors.items():
                    self.log(f"Internet por USB · {self.ctrl.label(serial)} · {error}")
                prepared = len(self.usb_internet.clients)
                label = f"{prepared} preparados de {len(serials)}. En el primer uso, acepta la conexión VPN de Gnirehtet en cada teléfono."
                if errors:
                    label += f" {len(errors)} con error. Consulta Actividad."
                self.usb_internet_label.config(text=label)
            elif not enabled:
                self.usb_internet_label.config(text="Desactivado")
            self.update_usb_internet()

        def failed(error):
            # 3-12-2026: sin esto, un error inesperado dejaba «ocupado» para siempre y el internet USB no se
            # volvía a actualizar hasta reabrir la ventana.
            self.usb_internet_busy = False
            self.usb_internet_label.config(text=f"No se pudo actualizar la conexión por USB: {error}")

        self.bg(work, done=finished, fail=failed)

    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Configuración")
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)

        frame = ttk.LabelFrame(body, text="Calidad de las pantallas espejadas", padding=8)
        frame.pack(fill="x")
        hd = tk.BooleanVar(value=self.cfg["hd_small_grid"])
        row = ttk.Frame(frame)
        size = ttk.Combobox(row, values=list(HD_SIZES), state="readonly", width=10)
        size.set(next((k for k, (px, _) in HD_SIZES.items() if px == int(self.cfg["hd_max_size"])), "1080 px"))

        def toggle():
            size.config(state="readonly" if hd.get() else "disabled")
        ttk.Checkbutton(frame, text=f"Mejorar la resolución cuando haya {HD_LIMIT} teléfonos espejados o menos",
                        variable=hd, command=toggle).pack(anchor="w")
        row.pack(anchor="w", padx=(22, 0), pady=6)
        ttk.Label(row, text="Resolución (lado mayor):").pack(side="left")
        size.pack(side="left", padx=6)
        toggle()
        count = len(self.ctrl.streams.streams)
        ttk.Label(frame, style="Hint.TLabel", wraplength=380, justify="left",
                  text=f"Ahora hay {count} pantalla(s) espejada(s). Con más de {HD_LIMIT}, la cuadrícula usa la "
                  f"calidad normal ({self.cfg['grid_max_size']} px) para no saturar el PC ni el USB. Si tienes "
                  "muchos conectados, oculta las pantallas que no necesites y las demás pasan a calidad alta."
                  ).pack(anchor="w")

        def save():
            px, rate = HD_SIZES[size.get()]
            changes = {"hd_small_grid": hd.get(), "hd_max_size": px, "hd_bit_rate": rate}
            hd_changed = (px, rate) != (int(self.cfg["hd_max_size"]), self.cfg["hd_bit_rate"])
            try:
                config.save(changes)
            except (OSError, ValueError) as e:
                messagebox.showerror("Login Control 3.0", f"No se pudo guardar config.json: {e}", parent=win)
                return
            self.cfg.update(changes)
            self.ctrl.streams.rebalance(hd_changed=hd_changed)
            self.show_quality()
            self.log("Resolución alta con " + (f"{HD_LIMIT} teléfonos o menos: {size.get()}." if hd.get()
                                               else f"{HD_LIMIT} teléfonos o menos: desactivada."))
            win.destroy()

        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(10, 0))
        ttk.Button(buttons, text="Guardar", command=save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancelar", command=win.destroy).pack(side="left")
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
