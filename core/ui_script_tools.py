"""Ventanas de historial y programación de la pestaña Scripts."""
import copy
import json
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from . import historial, horario_form, indicadores, scheduler, theme
from .script_store import RunHistory


class ScriptTools:
    def open_history(self):
        """Historial de ejecuciones. 3-12-2026 (auditoría 18): filtros, perfil, resultado por etapa y un detalle en
        texto (los datos técnicos en JSON siguen a un botón). Lo que se guarda no cambia."""
        win = tk.Toplevel(self.app.root)
        win.title('Historial de Scripts')
        win.bind('<Escape>', lambda e: win.destroy())
        win.geometry('1120x600')
        win.minsize(760, 420)
        body = ttk.Frame(win, padding=14)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Historial de ejecuciones', style='Section.TLabel').pack(anchor='w', pady=(0, 8))
        filtros = ttk.Frame(body)
        filtros.pack(fill='x', pady=(0, 6))
        ttk.Label(filtros, text='Buscar:').pack(side='left')
        buscar = ttk.Entry(filtros, width=24)
        buscar.pack(side='left', padx=(4, 12))
        ttk.Label(filtros, text='Estado:').pack(side='left')
        estado = ttk.Combobox(filtros, values=historial.ESTADOS, state='readonly', width=13)
        estado.set(historial.ESTADOS[0])
        estado.pack(side='left', padx=(4, 12))
        ttk.Label(filtros, text='Rutina:').pack(side='left')
        rutina = ttk.Combobox(filtros, values=(historial.TODAS,), state='readonly', width=30)
        rutina.set(historial.TODAS)
        rutina.pack(side='left', padx=(4, 12))
        cuenta = ttk.Label(filtros, text='', style='Hint.TLabel')
        cuenta.pack(side='right')
        tree = ttk.Treeview(body, columns=('inicio', 'perfil', 'estado', 'tel', 'resultado'), height=12)
        tree.heading('#0', text='Rutina')
        tree.column('#0', width=270)
        for key, text, width in [('inicio', 'Inicio', 95), ('perfil', 'Perfil o cuentas', 150), ('estado', 'Estado', 100),
                                 ('tel', 'Teléfonos', 95), ('resultado', 'Resultado', 380)]:
            tree.heading(key, text=text)
            tree.column(key, width=width)
        tree.pack(fill='both', expand=True)
        loading = ttk.Label(body, text='', style='Hint.TLabel')
        loading.pack(anchor='w', pady=(6, 0), before=tree)
        rows, todas = {}, []
        def show():
            rows.clear()
            tree.delete(*tree.get_children())
            visibles = historial.filtrar(todas, buscar.get(), estado.get(), rutina.get())
            for row in visibles:
                rows[row['id']] = row
                tree.insert('', 'end', iid=row['id'], text=row.get('nombre', row.get('script', '')),
                            values=(historial._fecha(row.get('inicio')), historial.perfil(row), row.get('estado', ''),
                                    historial.telefonos(row) or '', historial.resultado(row)))
            cuenta.config(text=f'{len(visibles)} de {len(todas)} ejecuciones')
        def fill(found):
            if not win.winfo_exists():
                return
            loading.config(text='')
            todas[:] = found
            rutina['values'] = (historial.TODAS,) + tuple(sorted({r.get('nombre', r.get('script', '')) for r in found}))
            show()
        def failed(error):
            if win.winfo_exists():
                loading.config(text=f'No se pudo leer el historial: {error}')
        def refresh():
            # 3-12-2026: se lee en segundo plano (son cientos de ejecuciones); la ventana no se queda parada.
            todas.clear()
            rows.clear()
            tree.delete(*tree.get_children())
            loading.config(text='Cargando el historial…')
            self.app.bg(RunHistory.list, self.cfg['script_history_dir'], done=fill, fail=failed)
        buscar.bind('<KeyRelease>', lambda e: show())
        estado.bind('<<ComboboxSelected>>', lambda e: show())
        rutina.bind('<<ComboboxSelected>>', lambda e: show())
        def selected():
            selection = tree.selection()
            return rows.get(selection[0]) if selection else None
        def texto_en_ventana(titulo, contenido, fuente):
            dialog = tk.Toplevel(win)
            dialog.title(titulo)
            dialog.geometry('820x600')
            dialog.bind('<Escape>', lambda e: dialog.destroy())
            text = tk.Text(dialog, wrap='word', font=fuente)
            text.pack(fill='both', expand=True, padx=12, pady=12)
            text.insert('1.0', contenido)
            text.configure(state='disabled')
            return dialog
        def details():
            row = selected()
            if not row:
                return
            from .ui_scripts import etiqueta  # aquí y no arriba: ui_scripts importa este módulo
            script = self.script_file(row.get('script'))
            contenido = historial.detalle(row, etiqueta=lambda clave: etiqueta(script, clave),
                                          nombre=self.app.ctrl.label)
            dialog = texto_en_ventana('Detalle de la ejecución', contenido, theme.FONT_SMALL)
            ttk.Button(dialog, text='Datos técnicos (JSON)', style='Quiet.TButton',
                       command=lambda: texto_en_ventana('Datos técnicos', json.dumps(row, ensure_ascii=False, indent=2),
                                                        theme.MONO)).pack(anchor='e', padx=12, pady=(0, 10))
        def retry():
            row = selected()
            if not row or not row.get('fallidos'):
                messagebox.showinfo('Historial', 'Selecciona una ejecución con teléfonos fallidos.', parent=win)
                return
            script = self.script_file(row.get('script'))
            if not script:
                messagebox.showerror('Historial', 'La rutina ya no está disponible. Actualiza la lista.', parent=win)
                return
            try:
                self.launch(script, row['fallidos'], row.get('params', {}), row.get('options', {}))
                win.destroy()
            except (OSError, ValueError, TypeError) as e:
                messagebox.showerror('Historial', str(e), parent=win)
        def export():
            row = selected()
            if not row:
                return
            path = filedialog.asksaveasfilename(parent=win, defaultextension='.csv', filetypes=[('CSV', '*.csv')])
            if path:
                try:
                    RunHistory.export_csv(row['carpeta'], path)
                except (OSError, ValueError) as e:
                    messagebox.showerror('Historial', str(e), parent=win)
        def folder():
            row = selected()
            if row and os.name == 'nt':
                os.startfile(row['carpeta'])
        buttons = ttk.Frame(body)
        buttons.pack(side='bottom', fill='x', pady=(10, 0), before=tree)
        for text, command in [('Actualizar', refresh), ('Ver detalle', details), ('Exportar completo', export),
                              ('Abrir carpeta', folder), ('Repetir fallidos', retry)]:
            ttk.Button(buttons, text=text, command=command).pack(side='left', padx=(0, 6))
        tree.bind('<Double-1>', lambda e: details())
        refresh()

    def open_schedules(self):
        if getattr(self, 'schedule_window', None) is not None and self.schedule_window.winfo_exists():
            self.schedule_window.lift()
            return
        win = tk.Toplevel(self.app.root)
        self.schedule_window = win
        win.title('Horarios de Scripts')
        win.bind('<Escape>', lambda e: win.destroy())
        win.geometry('1280x530')
        win.minsize(900, 430)
        body = ttk.Frame(win, padding=14)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Rutinas programadas', style='Section.TLabel').pack(anchor='w')
        ttk.Label(body, text='Hora local de este computador. Requiere la aplicación abierta; margen de 10 minutos.',
                  style='Hint.TLabel').pack(anchor='w', pady=(5, 12))
        # 9-12-2026: también qué script corre, con qué perfil y cómo se reparte en los teléfonos.
        self.schedule_tree = ttk.Treeview(body, columns=('script', 'perfil', 'modo', 'hora', 'dias', 'estado', 'resultado'))
        self.schedule_tree.heading('#0', text='Tarea')
        self.schedule_tree.column('#0', width=170)
        for key, title, width in [('script', 'Script', 170), ('perfil', 'Perfil', 140), ('modo', 'Teléfonos', 100),
                                  ('hora', 'Hora', 60), ('dias', 'Días', 90), ('estado', 'Próxima ejecución', 130),
                                  ('resultado', 'Último resultado', 320)]:
            self.schedule_tree.heading(key, text=title)
            self.schedule_tree.column(key, width=width)
        self.schedule_tree.pack(fill='both', expand=True)
        buttons = ttk.Frame(body)
        buttons.pack(side='bottom', fill='x', pady=10, before=self.schedule_tree)
        for text, fn in [('Nueva…', lambda: self.edit_schedule()), ('Editar…', self.edit_selected_schedule),
                         ('Activar / pausar', self.toggle_schedule), ('Ejecutar ahora', self.run_selected_schedule),
                         ('Eliminar', self.delete_schedule)]:
            ttk.Button(buttons, text=text, command=fn).pack(side='left', padx=(0, 6))
        self.schedule_tree.bind('<Double-1>', lambda e: self.edit_selected_schedule())
        self.refresh_schedule_window()

    def refresh_schedule_window(self):
        if hasattr(self.app, 'refresh_programacion'):
            self.app.refresh_programacion()  # auditoría 17: la vista conjunta, si está abierta
        tree = getattr(self, 'schedule_tree', None)
        if tree is None or not tree.winfo_exists():
            return
        selection = tree.selection()
        tree.delete(*tree.get_children())
        for task in self.store.tasks():
            try:
                at = scheduler.next_run(task, datetime.now())
                status = at.strftime('%d/%m %H:%M') if at else 'Pausada'
            except (ValueError, KeyError):
                status = 'Revisar horario'
            if task['id'] == self.scheduled_task_id:
                status = 'Ejecutándose'
            script = self.script_file(task['script'])
            perfil = horario_form.perfil_de(script, task.get('params', {})) if script else ''
            nombre_script = script.nombre if script else f"{task['script']} (no está)"
            tree.insert('', 'end', iid=task['id'], text=task.get('nombre') or task['script'],
                        values=(nombre_script, perfil or '—', horario_form.texto_modo(task.get('options', {})),
                                task['hora'], scheduler.days_text(task.get('dias', [])), status, task.get('resultado', '')))
        if selection and tree.exists(selection[0]):
            tree.selection_set(selection[0])

    def selected_schedule(self):
        tree = getattr(self, 'schedule_tree', None)
        selection = tree.selection() if tree is not None and tree.winfo_exists() else ()
        return next((t for t in self.store.tasks() if selection and t['id'] == selection[0]), None)

    def edit_selected_schedule(self):
        task = self.selected_schedule()
        if task:
            self.edit_schedule(task)

    def edit_schedule(self, task=None):
        """9-12-2026: el script, el modo de los teléfonos y el perfil se eligen aquí (antes se tomaba el script
        elegido en la pestaña y no se podía cambiar al editar). Lo que se guarda tiene el mismo formato."""
        nombres = {s.archivo: n for n, s in self.scripts.items()}
        try:
            if task:
                script = self.script_file(task['script'])
                if not script:
                    raise ValueError(f"La rutina programada ({task['script']}) no está en la carpeta de scripts.")
                params = copy.deepcopy(task.get('params', {}))
                options = copy.deepcopy(task.get('options', {}))
            else:
                script = self.current_script()
                if not script:
                    raise ValueError('No hay rutinas disponibles en la carpeta de scripts.')
                try:  # el formulario de la pestaña, si está bien; si no, la configuración guardada
                    params, options = self.read_params(), self.read_options()
                except (ValueError, TypeError):
                    params, options = horario_form.base_de(script, self.store.preset(script.archivo))
        except (ValueError, TypeError) as e:
            messagebox.showerror('Programación', str(e), parent=self.app.root)
            return
        # Lo de partida de cada script, para volver a él si se cambia en la lista y se regresa.
        bases = {script.archivo: (params, options)}
        estado = {'script': script}
        win = tk.Toplevel(self.app.root)
        win.title('Editar horario' if task else 'Programar rutina')
        win.transient(self.app.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=18)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Script a programar:').pack(anchor='w')
        script_combo = ttk.Combobox(body, values=list(self.scripts), state='readonly', width=46)
        script_combo.set(nombres.get(script.archivo, script.nombre))
        script_combo.pack(fill='x', pady=(3, 2))
        nota = ttk.Label(body, text='', style='Hint.TLabel', wraplength=450)
        nota.pack(anchor='w', pady=(0, 8))
        perfil_label = ttk.Label(body, text='Perfil donde se hará la ronda:')
        perfil_label.pack(anchor='w')
        perfil = ttk.Combobox(body, values=horario_form.PERFILES_PREDETERMINADOS, width=46)
        perfil.pack(fill='x', pady=(3, 2))
        perfil_nota = ttk.Label(body, text='', style='Hint.TLabel', wraplength=450)
        perfil_nota.pack(anchor='w', pady=(0, 8))
        ttk.Label(body, text='Cómo se ejecuta en los teléfonos:').pack(anchor='w')
        modo_row = ttk.Frame(body)
        modo_row.pack(fill='x', pady=(3, 8))
        modo = ttk.Combobox(modo_row, values=horario_form.MODOS, state='readonly', width=18)
        modo.pack(side='left')
        tanda = ttk.Spinbox(modo_row, from_=1, to=1000, width=5)
        tanda.pack(side='left', padx=(6, 4))
        tanda_label = ttk.Label(modo_row, text='teléfonos (cada tanda a la vez, una tras otra)', style='Hint.TLabel')
        tanda_label.pack(side='left')

        def modo_cambiado(event=None):
            en_tandas = modo.get() == horario_form.TANDAS
            tanda.configure(state='normal' if en_tandas else 'disabled')
            tanda_label.configure(text='teléfonos (cada tanda a la vez, una tras otra)' if en_tandas else
                                  'siempre así para «Envío de mensaje»' if horario_form.necesita_todos(estado['script'])
                                  else '')
        modo.bind('<<ComboboxSelected>>', modo_cambiado)

        def mostrar(s):
            p, o = bases[s.archivo]
            perfil.configure(state='normal')
            perfil.delete(0, 'end')
            clave = horario_form.campo_perfil(s)
            if clave:
                # Tarea nueva: el primero de la lista ya elegido; al editar, el que tenía la tarea.
                perfil.insert(0, horario_form.perfil_de(s, p) if task and s.archivo == task['script']
                              else horario_form.PERFILES_PREDETERMINADOS[0])
                perfil_label.configure(text='Perfil donde se hará la ronda:')
                perfil_nota.configure(text='Elige uno de la lista o escribe otro. Varios perfiles: sepáralos con comas.'
                                      if clave == 'cuentas' or s.archivo == 'ronda_completa.py'
                                      else 'Elige uno de la lista o escribe otro (usuario o enlace del perfil).')
            else:
                perfil.configure(state='disabled')
                perfil_nota.configure(text='Este script no usa perfil.')
            m, n = horario_form.modo_de(o)
            # 9-12-2026: «Envío de mensaje» va siempre con todos los teléfonos a la vez; no se puede cambiar.
            solo_todos = horario_form.necesita_todos(s)
            modo.configure(state='disabled' if solo_todos else 'readonly')
            modo.set(horario_form.TODOS if solo_todos else m)
            tanda.configure(state='normal')
            tanda.set(n)
            modo_cambiado()
            nota.configure(text='Las demás opciones salen de ' + ('esta tarea.' if task and s.archivo == task['script']
                           else 'la pestaña Scripts.' if not task and s.archivo == script.archivo
                           else 'la configuración guardada de este script.'))

        def script_cambiado(event=None):
            s = self.scripts.get(script_combo.get())
            if not s:
                return
            if s.archivo not in bases:
                bases[s.archivo] = horario_form.base_de(s, self.store.preset(s.archivo))
            anterior = estado['script']
            # El nombre sigue al script si no se había cambiado a mano.
            if name.get().strip() in ('', anterior.nombre, nombres.get(anterior.archivo, '')):
                name.delete(0, 'end')
                name.insert(0, s.nombre)
            estado['script'] = s
            mostrar(s)
        script_combo.bind('<<ComboboxSelected>>', script_cambiado)

        ttk.Label(body, text='Nombre de la tarea:').pack(anchor='w')
        name = ttk.Entry(body, width=48)
        name.insert(0, task.get('nombre', script.nombre) if task else script.nombre)
        name.pack(fill='x', pady=(3, 8))
        mostrar(script)
        ttk.Label(body, text='Hora local del PC (HH:MM):').pack(anchor='w')
        hour = ttk.Entry(body, width=12)
        hour.insert(0, task['hora'] if task else '09:00')
        hour.pack(anchor='w', pady=4)
        days = ttk.Frame(body)
        days.pack(fill='x', pady=8)
        day_vars = []
        for i, label in enumerate(('L', 'M', 'X', 'J', 'V', 'S', 'D')):
            var = tk.BooleanVar(value=bool(task and i in task.get('dias', [])))
            day_vars.append(var)
            ttk.Checkbutton(days, text=label, variable=var).pack(side='left', padx=(0, 8))
        ttk.Label(body, text='Ningún día marcado = todos los días.', style='Hint.TLabel').pack(anchor='w')
        all_phones = tk.BooleanVar(value=not task or not task.get('series'))
        ttk.Checkbutton(body, text='Todos los teléfonos conectados a esa hora', variable=all_phones).pack(anchor='w', pady=(10, 3))
        fixed = list(task.get('series', [])) if task else list(self.app.targets())
        fixed_label = ttk.Label(body, text=f'Lista fija: {len(fixed)} teléfono(s).', style='Hint.TLabel')
        fixed_label.pack(anchor='w')
        def current_selection():
            fixed[:] = self.app.targets()
            all_phones.set(False)
            fixed_label.config(text=f'Lista fija: {len(fixed)} teléfono(s).')
        ttk.Button(body, text='Usar selección actual', command=current_selection).pack(anchor='w', pady=5)
        active = tk.BooleanVar(value=task.get('activa', True) if task else True)
        ttk.Checkbutton(body, text='Tarea activa', variable=active).pack(anchor='w', pady=6)
        def save():
            try:
                h, m = scheduler.parse_time(hour.get())
                if not all_phones.get() and not fixed:
                    raise ValueError('Elige al menos un teléfono para la lista fija.')
                s = estado['script']
                p, o = bases[s.archivo]
                p = horario_form.con_perfil(s, p, perfil.get())
                horario_form.revisar_modo(s, modo.get())
                o = horario_form.con_modo(o, modo.get(), tanda.get())
                s.validar(p)
                record = copy.deepcopy(task) if task else {}
                if task and s.archivo != task['script']:
                    record['resultado'] = ''  # el último resultado era de otro script
                record.update(nombre=name.get().strip() or s.nombre, script=s.archivo,
                              params=p, options=o, hora=f'{h:02d}:{m:02d}',
                              dias=[i for i, v in enumerate(day_vars) if v.get()],
                              series=[] if all_phones.get() else fixed, activa=active.get())
                self.store.put_task(record)
                win.destroy()
                self.refresh_schedule_window()
            except (OSError, ValueError, TypeError) as e:
                messagebox.showerror('Programación', str(e), parent=win)
        buttons = ttk.Frame(body)
        buttons.pack(fill='x', pady=(12, 0))
        ttk.Button(buttons, text='Guardar horario', style='Accent.TButton', command=save).pack(side='right')
        ttk.Button(buttons, text='Cancelar', command=win.destroy).pack(side='right', padx=6)
        win.bind('<Escape>', lambda e: win.destroy())

    def toggle_schedule(self):
        task = self.selected_schedule()
        if task:
            try:
                self.store.update_task(task['id'], activa=not task.get('activa', True))
                self.refresh_schedule_window()
            except OSError as e:
                messagebox.showerror('Programación', str(e), parent=self.app.root)

    def delete_schedule(self):
        task = self.selected_schedule()
        if task and messagebox.askyesno('Eliminar horario', '¿Eliminar esta tarea programada?', parent=self.app.root):
            try:
                self.store.delete_task(task['id'])
                self.refresh_schedule_window()
            except OSError as e:
                messagebox.showerror('Programación', str(e), parent=self.app.root)

    def run_selected_schedule(self):
        task = self.selected_schedule()
        if task:
            try:
                self.run_schedule(task)
            except (OSError, ValueError, TypeError) as e:
                messagebox.showerror('Programación', str(e), parent=self.app.root)

    def run_schedule(self, task):
        script = self.script_file(task['script'])
        if not script:
            raise ValueError('La rutina programada no está disponible.')
        serials = task.get('series') or self.app.ctrl.ready()
        run = self.launch(script, serials, task.get('params', {}), task.get('options', {}), scheduled_id=task['id'],
                          origen=indicadores.por_horario(task.get('nombre') or script.nombre))
        self.store.update_task(task['id'], resultado='En curso · '+run.historial.id)
        self.refresh_schedule_window()

    def tick_schedules(self):
        if self.app.closing:
            return
        try:
            now = datetime.now()
            for task in self.store.tasks():
                if not scheduler.due(task, now):
                    continue
                self.store.update_task(task['id'], ultima=now.strftime('%Y-%m-%d %H:%M'))
                if self._running or self._checking:
                    self.store.update_task(task['id'], resultado='Omitida: hay otra ejecución o validación en curso')
                    continue
                try:
                    self.run_schedule(task)
                except (OSError, ValueError, TypeError) as e:
                    self.store.update_task(task['id'], resultado='No iniciada: '+str(e))
                    self.app.log('Tarea de Scripts: '+str(e))
            self.refresh_schedule_window()
        except Exception as e:
            self.app.log('No se pudieron revisar los horarios de Scripts: '+str(e))
        finally:
            if not self.app.closing:
                self.app.root.after(15000, self.tick_schedules)
