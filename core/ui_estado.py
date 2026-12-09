"""Cabecera «En curso», a cuántos teléfonos va cada botón y Registro (auditoría 11, 14 y 15).

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class IndicadoresMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    # Auditoría 14: cada botón dice a cuántos teléfonos va (mismos botones, mismas funciones)

    def watch_target(self, button, text):
        if text in TARGET_TEXTS:
            self.target_buttons.append((button, TARGET_TEXTS[text]))

    def update_target_labels(self):
        ready, chosen = self.ctrl.ready(), self.selected()
        transport = [getattr(self.ctrl.devices.get(s), "transport", "") for s in chosen]
        values = {"destino": indicadores.destino(len(chosen), len(ready)), "n": len(chosen) or len(ready),
                  "usb": transport.count("usb"), "wifi": transport.count("wifi")}
        if values == getattr(self, "_target_values", None):
            return
        self._target_values = values
        for button, template in self.target_buttons:
            button.config(text=template.format(**values))
        if hasattr(self, "target_hint"):
            self.target_hint.config(text=indicadores.pista_destino(len(chosen), len(ready)))
        if hasattr(self, "console_button"):  # la consola usa solo la selección; sin ella corre una vez sin -s
            self.console_button.config(text=f"Ejecutar en {len(chosen)}" if chosen else "Ejecutar sin -s")

    # Auditoría 11: «En curso» de la cabecera

    def refresh_en_curso(self):
        tab = self.scripts_tab
        run = tab.run if tab.run is not None and tab.run.activa else None
        tareas = []
        for task_id in self.scheduler.running.copy():  # la cambia el hilo de cada tarea: copia de una vez
            task = self.task_store.get(task_id) or {}
            tareas.append(task.get("nombre") or task.get("macro") or str(task_id))
        main, claude, stoppable = indicadores.en_curso(run, tab.origen if run else "", tab._checking,
                                                       self.player.running(), tareas, self.ultima_claude)
        self.en_curso_label.config(text=main, style="State.TLabel" if main == "Nada en curso" else "StateBusy.TLabel")
        self.claude_state_label.config(text=claude)
        self.stop_all_button.state(["!disabled"] if stoppable else ["disabled"])

    def en_curso_timer(self):
        if self.closing:
            return
        try:
            self.refresh_en_curso()
        except Exception as e:
            if not getattr(self, "_en_curso_failed", False):  # una sola vez, no cada segundo
                self._en_curso_failed = True
                self.report_error("actualizar el indicador «En curso»", e)
        finally:
            if not self.closing:
                self.root.after(EN_CURSO_MS, self.en_curso_timer)

    def stop_everything(self):
        """■ Detener de la cabecera: las mismas paradas que los Detener de Scripts y de Macros."""
        run = self.scripts_tab.run
        if run is not None and run.activa:
            self.scripts_tab.stop()
        if self.player.running() or self.scheduler.running:
            self.stop_playback()
        self.refresh_en_curso()

    # Auditoría 15: Registro con filtro y errores sin leer

    def toggle_activity(self):
        visible = not self.activity_body.winfo_manager()
        if not visible:
            self.activity_body.pack_forget()
            self.activity_toggle.config(text="Mostrar")
        else:
            self.activity_body.pack(fill="x")
            self.activity_toggle.config(text="Ocultar")
            self.log_text.see("end")
            if self.log_filter.get() == "Errores":
                self.registro.leidos()
                self.show_unread()
        self.remember({"registro_visible": visible})

    def remember(self, changes):
        """Guarda una preferencia de la ventana en config.json (como el zoom adaptativo)."""
        try:
            config.save(changes)
        except (OSError, ValueError) as e:
            self.log(f"No se pudo guardar en config.json: {e}")

    @staticmethod
    def log_tags(line):
        return ("error",) if line["error"] else ("claude",) if line["origen"] == registro.CLAUDE else ()

    def render_log(self):
        """Vuelve a llenar el Registro con las líneas que pasan el filtro elegido."""
        log_filter = self.log_filter.get()
        if log_filter == "Errores":
            self.registro.leidos()
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        for line in self.registro.ver(log_filter)[-1000:]:
            self.log_text.insert("end", f"{line['hora']}  {line['texto']}\n", self.log_tags(line))
        self.log_text.see("end")
        self.log_text.config(state="disabled")
        self.show_unread()

    def show_unread(self):
        n = self.registro.sin_leer
        if n:
            self.unread_button.config(text=f"⚠ {indicadores.plural(n, 'error', 'errores')} sin leer")
            if not self.unread_button.winfo_manager():
                self.unread_button.pack(side="right", padx=(6, 0))
        elif self.unread_button.winfo_manager():
            self.unread_button.pack_forget()

    def show_errors(self):
        if not self.activity_body.winfo_manager():
            self.toggle_activity()
        self.log_filter.set("Errores")
        self.render_log()
