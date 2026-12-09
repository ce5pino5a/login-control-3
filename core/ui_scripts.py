"""Panel de rutinas: opciones persistentes, ciclos, progreso e historial."""
import copy
import csv
import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import config, horario_form, indicadores, motor, ocupacion as ocupacion_mod, secuencia, theme
from .script_store import ScriptStore
from .ui_script_tools import ScriptTools

TITLE = "Login Control 3.0"
MODES = ("Una vez", "N ciclos", "Continuo hasta Detener")
OTRAS_OPCIONES = "Otras opciones"


def etiqueta(script, key):
    """Nombre legible de un parámetro (3-12-2026, auditoría 13): el de ETIQUETAS del script o la clave con
    espacios y mayúscula inicial. Solo se muestra: la clave que se guarda es la misma."""
    texto = getattr(script, 'etiquetas', {}).get(key) if script else None
    if not texto:
        texto = key.replace('_', ' ').strip()
        texto = texto[:1].upper() + texto[1:]
    return texto


def grupos_de_parametros(script):
    """[(título de sección o '', [claves])]: las SECCIONES del script en su orden y, al final, las claves que no
    estén en ninguna. Sin SECCIONES, una sola lista sin título, en el orden de PARAMETROS."""
    claves = list(script.parametros)
    grupos, usadas = [], set()
    for titulo, lista in getattr(script, 'secciones', []):
        dentro = [k for k in lista if k in script.parametros and k not in usadas]
        if dentro:
            grupos.append((titulo, dentro))
            usadas.update(dentro)
    resto = [k for k in claves if k not in usadas]
    if resto:
        grupos.append((OTRAS_OPCIONES if grupos else '', resto))
    return grupos


class ScriptsTab(ScriptTools):
    def __init__(self, app):
        self.app, self.cfg = app, app.cfg
        self.scripts, self.campos, self.columnas = {}, {}, []
        self.run = None
        self._running = self._checking = False
        self.scheduled_task_id = None
        # 3-12-2026 (auditoría 12): quién lanzó la última rutina (ti, Claude o un horario) y cuándo.
        self.origen, self.lanzada, self.terminada = indicadores.POR_TI, None, None
        # Auditoría 25: los Horarios van a programacion.json si la ventana lo tiene (las pruebas, sin él).
        self.store = ScriptStore(self.cfg['script_settings_file'], archivo=getattr(app, 'programacion', None))
        outer = ttk.Frame(app.nb)
        app.nb.add(outer, text="Scripts")
        hero = ttk.Frame(outer, padding=(14, 12))
        hero.pack(fill="x")
        tools = ttk.Frame(hero)
        tools.pack(fill="x", pady=(0, 6))
        ttk.Label(tools, text="BIBLIOTECA DE RUTINAS", style="Kicker.TLabel").pack(side="left")
        # Auditoría 17: «Programación» = tareas de Macros y Horarios juntos (App.open_programacion).
        if hasattr(app, 'open_programacion'):
            ttk.Button(tools, text="Programación", style="Quiet.TButton",
                       command=app.open_programacion).pack(side="right", padx=(4, 0))
        ttk.Button(tools, text="Horarios", style="Quiet.TButton", command=self.open_schedules).pack(side="right")
        ttk.Button(tools, text="Historial", style="Quiet.TButton", command=self.open_history).pack(side="right", padx=4)
        frame = ttk.Frame(hero)
        frame.pack(fill="x")
        selector = ttk.Frame(frame)
        selector.pack(fill="x")
        ttk.Button(selector, text="Carpeta", style="Quiet.TButton", command=self.open_dir).pack(side="right")
        ttk.Button(selector, text="↻", width=3, style="Quiet.TButton", command=self.reload).pack(side="right", padx=4)
        self.combo = ttk.Combobox(selector, state="readonly")
        self.combo.pack(side="left", fill="x", expand=True)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.show_script())
        self.desc = ttk.Label(frame, style="Hint.TLabel", wraplength=440, justify="left")
        self.desc.pack(anchor="w", pady=(8, 2))
        # Qué rutina corre (o corrió) y quién la lanzó: el selector puede mostrar otra (auditoría 12).
        self.running_note = ttk.Label(frame, style="Running.TLabel", wraplength=440, justify="left")
        frame.bind('<Configure>', lambda e: (self.desc.configure(wraplength=max(220, e.width-8)),
                                             self.running_note.configure(wraplength=max(220, e.width-8))))

        self.views = ttk.Notebook(outer, style="Steps.TNotebook")
        self.views.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.scroll = theme.ScrollTab(self.views, "01  Configurar")
        app.scroll_tabs.append(self.scroll)
        tab = self.scroll.body
        self.execution_view = ttk.Frame(self.views, padding=12)
        self.results_view = ttk.Frame(self.views, padding=12)
        self.views.add(self.execution_view, text="02  Seguimiento")
        self.views.add(self.results_view, text="03  Resultados")

        self.params_frame = ttk.LabelFrame(tab, text="Opciones de la rutina")
        self.params_frame.pack(fill="x", padx=6, pady=4)
        saved = ttk.Frame(tab)
        saved.pack(fill="x", padx=8, pady=(2, 8))
        ttk.Button(saved, text="Guardar configuración", command=self.save_current).pack(side="left")
        ttk.Button(saved, text="Valores iniciales", command=lambda: self.show_script(False)).pack(side="left", padx=5)

        frame = ttk.LabelFrame(tab, text="Repetición y teléfonos")
        frame.pack(fill="x", padx=6, pady=4)
        # 'uno' = un teléfono a la vez · 'todos' = todos en paralelo · 'tandas' = de N en N (30-11-2026)
        self.phone_mode = tk.StringVar(value='uno')
        ttk.Radiobutton(frame, text="Un teléfono a la vez", variable=self.phone_mode, value='uno',
                        command=self.phone_mode_changed).pack(anchor="w")
        ttk.Radiobutton(frame, text="Teléfonos en paralelo", variable=self.phone_mode, value='todos',
                        command=self.phone_mode_changed).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Radiobutton(row, text="En tandas de", variable=self.phone_mode, value='tandas',
                        command=self.phone_mode_changed).pack(side="left")
        self.batch_size = ttk.Spinbox(row, from_=1, to=1000, width=5)
        self.batch_size.set(10)
        self.batch_size.pack(side="left", padx=(4, 4))
        ttk.Label(row, text="teléfonos").pack(side="left")
        ttk.Label(frame, text="En tandas: cada tanda va a la vez y la siguiente empieza cuando termina la anterior.",
                  style="Hint.TLabel", wraplength=430).pack(anchor="w", pady=(2, 0))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(8, 3))
        self.mode = ttk.Combobox(row, values=MODES, state="readonly", width=23)
        self.mode.pack(side="left", fill="x", expand=True)
        self.mode.bind("<<ComboboxSelected>>", self.mode_changed)
        self.cycle_count = ttk.Spinbox(row, from_=1, to=100000, width=6)
        self.cycle_count.set(1)
        self.cycle_count.pack(side="left", padx=(6, 0))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Pausa entre ciclos (s):").pack(side="left")
        self.cycle_pause = ttk.Entry(row, width=9)
        self.cycle_pause.insert(0, '30')
        self.cycle_pause.pack(side="right")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(10, 3))
        ttk.Label(row, text="Reintentos automáticos:").pack(side="left")
        self.auto_retries = ttk.Combobox(row, values=('0', '1', '2'), state='readonly', width=6)
        self.auto_retries.set('2')
        self.auto_retries.pack(side="right")
        self.auto_retries.bind('<<ComboboxSelected>>', self.retries_changed)
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Espera antes de reintentar (s):").pack(side="left")
        self.retry_pause = ttk.Entry(row, width=9)
        self.retry_pause.insert(0, '5')
        self.retry_pause.pack(side="right")
        ttk.Label(frame, text="Solo se reintentan los teléfonos fallidos. Si agotan los intentos, se apartan de los ciclos siguientes. Los bloqueos y las reversiones pendientes requieren revisión.",
                  style="Hint.TLabel", wraplength=430).pack(anchor="w", pady=(6, 9))
        self.preflight_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="Validar teléfono antes de cada ciclo", variable=self.preflight_var).pack(anchor="w")
        ttk.Button(frame, text="Validar ahora", command=self.validate_now).pack(anchor="w", pady=5)

        ttk.Label(self.execution_view, text="Cada teléfono, en tiempo real", style="Section.TLabel").pack(anchor="w", pady=(4, 6))
        ttk.Label(self.execution_view, text="Estado y paso actual de cada dispositivo.",
                  style="Hint.TLabel", wraplength=420).pack(anchor="w", pady=(0, 10))
        frame = ttk.Frame(self.execution_view)
        frame.pack(fill="both", expand=True)
        self.phones = ttk.Treeview(frame, columns=('estado', 'ciclo', 'paso'), height=4)
        self.phones.heading('#0', text='Teléfono')
        self.phones.column('#0', width=140)
        for col, title, width in [('estado', 'Estado', 105), ('ciclo', 'Ciclo', 50), ('paso', 'Paso actual', 240)]:
            self.phones.heading(col, text=title)
            self.phones.column(col, width=width)
        bar = ttk.Scrollbar(frame, orient='horizontal', command=self.phones.xview)
        self.phones.configure(xscrollcommand=bar.set)
        bar.pack(side='bottom', fill='x')
        vertical = ttk.Scrollbar(frame, orient='vertical', command=self.phones.yview)
        vertical.pack(side='right', fill='y')
        self.phones.configure(yscrollcommand=vertical.set)
        self.phones.pack(fill='both', expand=True)

        ttk.Label(self.results_view, text="Resultados de la ejecución", style="Section.TLabel").pack(anchor="w", pady=(4, 12))
        frame = ttk.Frame(self.results_view)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, show="headings", height=6)
        bar = ttk.Scrollbar(frame, orient="horizontal", command=self.table.xview)
        self.table.configure(xscrollcommand=bar.set)
        bar.pack(side="bottom", fill="x")
        tools = ttk.Frame(frame)
        tools.pack(side='bottom', fill='x', pady=(8, 4))
        ttk.Button(tools, text="Copiar tabla", command=self.copy_table).pack(side='left')
        ttk.Button(tools, text="Exportar CSV", command=self.export_table).pack(side='left', padx=5)
        ttk.Label(frame, text="Vista: últimas 2000 filas. Historial: resultados completos.",
                  style='Hint.TLabel', wraplength=430).pack(side='bottom', anchor='w', pady=6)
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        vertical.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=vertical.set)
        self.table.pack(fill="both", expand=True)

        # El botón Detener permanece visible aunque se desplace el formulario.
        actions = ttk.Frame(outer, padding=(14, 12))
        actions.pack(side='bottom', fill='x', before=self.views)
        ttk.Separator(actions).pack(fill="x", pady=(0, 12))
        row = ttk.Frame(actions)
        row.pack(fill='x')
        self.run_button = ttk.Button(row, text="▶ Ejecutar", style="Accent.TButton", command=self.start)
        self.run_button.pack(side='left', fill='x', expand=True)
        self.stop_button = ttk.Button(row, text="■ Detener", style="Danger.TButton", command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=5)
        self.retry_button = ttk.Button(row, text="Repetir fallidos", command=self.retry_failed, state='disabled')
        self.retry_button.pack(side='left')
        self.progress = ttk.Progressbar(actions, maximum=100)
        self.progress.pack(fill='x', pady=(8, 5))
        self.status = ttk.Label(actions, text="Sin ejecutar. Sin selección, se usan todos los conectados.",
                                style='Hint.TLabel', wraplength=430)
        self.status.pack(anchor='w')
        actions.bind('<Configure>', lambda e: self.status.configure(wraplength=max(250, e.width-20)))
        self.reload()
        self.scroll.bind_wheel()
        if self.store.problem:
            self.app.log('Configuraciones de Scripts: '+self.store.problem)
        self.app.root.after(15000, self.tick_schedules)

    def reload(self):
        if self._running:
            messagebox.showinfo(TITLE, 'Detén la rutina antes de actualizar la lista.')
            return
        previous = self.combo.get()
        self.scripts = {}
        for file, script in motor.listar(self.cfg['scripts_dir']):
            if isinstance(script, str):
                self.app.log(f'Script {file}: {script}')
                continue
            name = script.nombre if script.nombre not in self.scripts else f'{script.nombre} ({file})'
            self.scripts[name] = script
        self.combo['values'] = list(self.scripts)
        self.combo.set(previous if previous in self.scripts else next(iter(self.scripts), ''))
        self.show_script()

    def open_dir(self):
        os.makedirs(self.cfg['scripts_dir'], exist_ok=True)
        if os.name == 'nt':
            os.startfile(self.cfg['scripts_dir'])

    def current_script(self):
        return self.scripts.get(self.combo.get())

    def script_file(self, filename):
        return next((s for s in self.scripts.values() if s.archivo == filename), None)

    def show_script(self, use_saved=True):
        for child in self.params_frame.winfo_children():
            child.destroy()
        self.campos = {}
        script = self.current_script()
        if not script:
            self.desc.config(text='No hay rutinas disponibles.')
            return
        preset = self.store.preset(script.archivo) if use_saved else {}
        values = preset.get('params', {})
        if not isinstance(values, dict):
            values = {}
        self.desc.config(text=script.descripcion)
        if not script.parametros:
            ttk.Label(self.params_frame, text='Esta rutina no tiene parámetros.').grid(sticky='w')
        # 3-12-2026 (auditoría 13): secciones y nombres legibles; mismos campos, claves y valores.
        i = 0
        for titulo, claves in grupos_de_parametros(script):
            if titulo:
                ttk.Label(self.params_frame, text=titulo.upper(), style='Kicker.TLabel').grid(
                    row=i, column=0, columnspan=2, sticky='w', pady=(12 if i else 2, 4))
                i += 1
            for key in claves:
                self.param_row(script, key, values, i)
                i += 2
        self.params_frame.columnconfigure(1, weight=1)
        self.set_options(preset.get('options', {}))
        self.scroll.bind_wheel(self.params_frame)
        self.show_running_note()  # el aviso dice el nombre solo si la elegida es otra

    def param_row(self, script, key, values, i):
        """Una fila del formulario (filas i e i+1): nombre, campo y ayuda. Igual que antes salvo el nombre."""
        default = script.parametros[key]
        raw = values.get(key, default)
        ttk.Label(self.params_frame, text=etiqueta(script, key)+':').grid(row=i, column=0, sticky='nw', padx=(0, 6), pady=3)
        choices = getattr(script, 'opciones', {}).get(key)
        if choices and isinstance(default, str):
            widget = ttk.Combobox(self.params_frame, values=choices, state='readonly')
            widget.set(raw if raw in choices else default)
            widget.grid(row=i, column=1, sticky='ew', pady=3)
        elif isinstance(default, bool):
            widget = tk.BooleanVar(value=raw if isinstance(raw, bool) else default)
            ttk.Checkbutton(self.params_frame, variable=widget).grid(row=i, column=1, sticky='w')
        elif key in horario_form.CAMPOS_PERFIL and isinstance(default, (list, tuple)):
            # 9-12-2026: «Cuentas a recorrer» sigue siendo una lista (una por línea); debajo, los perfiles
            # predeterminados para añadirlos sin escribirlos.
            caja = ttk.Frame(self.params_frame)
            caja.grid(row=i, column=1, sticky='ew', pady=3)
            caja.columnconfigure(0, weight=1)
            widget = tk.Text(caja, height=3, width=28, font=theme.FONT_SMALL)
            widget.insert('1.0', '\n'.join(map(str, raw)) if isinstance(raw, (list, tuple)) else str(raw))
            widget.grid(row=0, column=0, columnspan=2, sticky='ew')
            elegir = ttk.Combobox(caja, values=horario_form.PERFILES_PREDETERMINADOS, state='readonly', width=20)
            elegir.set(horario_form.PERFILES_PREDETERMINADOS[0])
            elegir.grid(row=1, column=0, sticky='ew', pady=(4, 0))
            ttk.Button(caja, text='Añadir', style='Quiet.TButton',
                       command=lambda t=widget, c=elegir: self.anadir_perfil(t, c.get())
                       ).grid(row=1, column=1, padx=(4, 0), pady=(4, 0))
        elif isinstance(default, (list, tuple)) or isinstance(default, str) and '\n' in default:
            widget = tk.Text(self.params_frame, height=3, width=28, font=theme.FONT_SMALL)
            widget.insert('1.0', '\n'.join(map(str, raw)) if isinstance(raw, (list, tuple)) else str(raw))
            widget.grid(row=i, column=1, sticky='ew', pady=3)
        elif key in horario_form.CAMPOS_PERFIL and isinstance(default, str):
            # 9-12-2026: «Perfil» con los predeterminados para elegir; se puede escribir otro.
            widget = ttk.Combobox(self.params_frame, values=horario_form.PERFILES_PREDETERMINADOS)
            widget.set(str(raw))
            widget.grid(row=i, column=1, sticky='ew', pady=3)
        else:
            widget = ttk.Entry(self.params_frame)
            widget.insert(0, str(raw))
            widget.grid(row=i, column=1, sticky='ew', pady=3)
        help_text = getattr(script, 'ayuda_parametros', {}).get(key)
        if help_text:
            help_label = ttk.Label(self.params_frame, text=help_text, style='Hint.TLabel', wraplength=410)
            help_label.grid(row=i+1, column=0, columnspan=2, sticky='ew', pady=(0, 8))
            help_label.bind('<Configure>', lambda e, label=help_label: label.configure(wraplength=max(180,e.width-8)))
        self.campos[key] = widget, default

    @staticmethod
    def anadir_perfil(texto, perfil):
        """Añade el perfil elegido como una línea más de la lista, si no estaba ya."""
        actuales = [l.strip() for l in texto.get('1.0', 'end').splitlines() if l.strip()]
        if perfil and perfil.lower() not in (a.lower() for a in actuales):
            texto.delete('1.0', 'end')
            texto.insert('1.0', '\n'.join(actuales + [perfil]))

    def set_options(self, options):
        if not isinstance(options, dict):
            options = {}
        try:
            cycles, pause = motor.validar_ciclos(options.get('cycles', 1), options.get('pause', 30))
        except (ValueError, TypeError):
            cycles, pause = 1, 30
        try:
            batch = motor.validar_tanda(options.get('batch', 0))
        except (ValueError, TypeError):
            batch = 0
        self.phone_mode.set('tandas' if batch else 'todos' if options.get('parallel') is True else 'uno')
        self.batch_size.configure(state='normal')
        self.batch_size.set(batch or 10)
        self.phone_mode_changed()
        self.preflight_var.set(options.get('preflight', True) is not False)
        self.mode.set(MODES[2] if cycles == 0 else MODES[0] if cycles == 1 else MODES[1])
        self.cycle_count.configure(state='normal')
        self.cycle_count.set(max(1, cycles))
        self.cycle_pause.configure(state='normal')
        self.cycle_pause.delete(0, 'end')
        self.cycle_pause.insert(0, str(pause))
        self.mode_changed()
        try:
            retries, delay = motor.validar_reintentos(options.get('retries', 2), options.get('retry_pause', 5))
        except (ValueError, TypeError):
            retries, delay = 2, 5
        self.auto_retries.set(str(retries))
        self.retry_pause.configure(state='normal')
        self.retry_pause.delete(0, 'end')
        self.retry_pause.insert(0, str(delay))
        self.retries_changed()

    def phone_mode_changed(self, event=None):
        # 9-12-2026: con «Envío de mensaje» elegido el modo vuelve solo a «Teléfonos en paralelo».
        if horario_form.necesita_todos(self.current_script()) and self.phone_mode.get() != 'todos':
            self.phone_mode.set('todos')
            self.status.config(text='«Envío de mensaje» se ejecuta siempre con todos los teléfonos a la vez.')
        self.batch_size.configure(state='normal' if self.phone_mode.get() == 'tandas' else 'disabled')

    def read_batch(self):
        if self.phone_mode.get() != 'tandas':
            return 0
        batch = motor.validar_tanda(self.batch_size.get())
        if batch < 1:
            raise ValueError('Las tandas empiezan en 1 teléfono.')
        return batch

    def retries_changed(self, event=None):
        self.retry_pause.configure(state='disabled' if self.auto_retries.get() == '0' else 'normal')

    def mode_changed(self, event=None):
        self.cycle_count.configure(state='normal' if self.mode.get() == MODES[1] else 'disabled')
        self.cycle_pause.configure(state='disabled' if self.mode.get() == MODES[0] else 'normal')

    def read_params(self):
        result = {}
        script = self.current_script()
        # En el orden de PARAMETROS, como antes de las secciones: lo que se guarda queda igual.
        orden = [k for k in (script.parametros if script else ()) if k in self.campos]
        for key in orden + [k for k in self.campos if k not in orden]:
            widget, default = self.campos[key]
            raw = widget.get('1.0', 'end') if isinstance(widget, tk.Text) else widget.get()
            try:
                result[key] = motor.convertir(raw, default)
            except (ValueError, TypeError):
                raise ValueError(f'Revisa el valor de «{etiqueta(script, key)}».')
        return result

    def read_options(self):
        mode = self.mode.get()
        if mode not in MODES:
            raise ValueError('Elige el modo de repetición.')
        cycles = 0 if mode == MODES[2] else 1
        if mode == MODES[1]:
            cycles = int(self.cycle_count.get())
            if cycles < 1:
                raise ValueError('El número de ciclos empieza en 1.')
        cycles, pause = motor.validar_ciclos(cycles, self.cycle_pause.get().replace(',', '.'))
        retries, retry_pause = motor.validar_reintentos(self.auto_retries.get(), self.retry_pause.get().replace(',', '.'))
        batch = self.read_batch()
        return {'parallel': self.phone_mode.get() != 'uno', 'batch': batch, 'cycles': cycles, 'pause': pause,
                'preflight': self.preflight_var.get(), 'retries': retries, 'retry_pause': retry_pause}

    def save_current(self):
        script = self.current_script()
        if not script:
            return
        try:
            params, options = self.read_params(), self.read_options()
            script.validar(params)
            self.store.save_preset(script.archivo, params, options)
            self.status.config(text='Configuración guardada para '+script.nombre)
        except (OSError, ValueError, TypeError) as e:
            messagebox.showerror(TITLE, str(e), parent=self.app.root)

    def start(self):
        script = self.current_script()
        if not script:
            return
        try:
            self.launch(script, self.app.targets(), self.read_params(), self.read_options())
        except (ValueError, TypeError, OSError) as e:
            messagebox.showerror(TITLE, str(e), parent=self.app.root)

    def launch(self, script, serials, params, options, scheduled_id=None, origen=None):
        """origen: quién la lanza, solo para mostrarlo (indicadores.POR_CLAUDE, por_horario(…)); por defecto, tú."""
        if self._running or self._checking:
            raise ValueError('Ya hay una rutina o validación en curso.')
        if not serials:
            raise ValueError('No hay teléfonos para esta ejecución.')
        # Auditoría 19: un solo automatismo por teléfono. Los que maneja una macro o tarea se quedan fuera y se avisa;
        # si no queda ninguno, no se lanza.
        ocupacion = getattr(self.app, 'ocupacion', None)
        if ocupacion is not None:
            serials, ocupados = ocupacion.tomar(self, ocupacion_mod.rutina(script.nombre), list(serials))
            if ocupados:
                texto = ocupacion_mod.nota(ocupados, self.app.ctrl.display_name)
                if not serials:
                    raise ValueError(f'Todos los teléfonos están ocupados: {texto}. Espera a que terminen o detenlos.')
                self.app.log(f'Aviso: {script.nombre} no usa {texto}.')
        try:
            run = self.crear_ejecucion(script, serials, params, options)
        except Exception:
            if ocupacion is not None:
                ocupacion.soltar(self)
            raise
        self.run = run
        self.scheduled_task_id = scheduled_id
        self._running = True
        self.phones.heading('ciclo', text='Etapa' if getattr(run, 'es_secuencia', False) else 'Ciclo')
        self.table.delete(*self.table.get_children())
        self.columnas = []
        self.table['columns'] = ()
        self.phones.delete(*self.phones.get_children())
        for serial in serials:
            self.phones.insert('', 'end', iid=serial, text=self.app.ctrl.display_name(serial), values=('Pendiente', '—', ''))
        self.combo.configure(state='disabled')
        self.run_button.configure(state='disabled')
        self.retry_button.configure(state='disabled')
        self.stop_button.configure(state='normal')
        self.progress.stop()
        self.progress.configure(mode='indeterminate' if run.ciclos == 0 else 'determinate', value=0)
        if run.ciclos == 0:
            self.progress.start(50)
        self.views.select(self.execution_view)
        self.status.config(text='Comenzando '+script.nombre)
        self.origen = origen or (indicadores.por_horario('programado') if scheduled_id else indicadores.POR_TI)
        self.lanzada, self.terminada = datetime.now(), None
        try:
            run.start()
        except Exception:
            self._running = False
            if ocupacion is not None:
                ocupacion.soltar(self)
            raise
        self.show_running_note()
        return run

    def crear_ejecucion(self, script, serials, params, options):
        # 9-12-2026: «Envío de mensaje» siempre con todos los teléfonos a la vez, la lance quien la lance (tú, un
        # horario o Claude); antes fallaba en cada teléfono si venía uno a uno o en tandas.
        options, cambiado = horario_form.forzar_modo(script, options)
        if cambiado:
            self.app.log(f'{script.nombre}: se ejecuta con todos los teléfonos a la vez (lo necesita para '
                         'que los teléfonos se esperen entre sí).')
        if secuencia.es_secuencia(script):
            # 3-12-2026: rutina por etapas (p. ej. «Ronda completa»): un script detrás de otro.
            return secuencia.Secuencia(self.app.ctrl, self.cfg, script, serials, params, options,
                                       obtener_script=self.script_file, preset=self.store.preset,
                                       on_event=lambda kind, data: self.app.events.put(('script', kind, data)))
        return motor.Ejecucion(self.app.ctrl, self.cfg, script, serials, params, options.get('parallel', False),
                               on_event=lambda kind, data: self.app.events.put(('script', kind, data)),
                               ciclos=options.get('cycles', 1), pausa_ciclos=options.get('pause', 30),
                               validar=options.get('preflight', True), reintentos=options.get('retries', 2),
                               pausa_reintentos=options.get('retry_pause', 5), por_tanda=options.get('batch', 0))

    def show_running_note(self):
        """Aviso «En curso: … · lanzada por …» (auditoría 12). Solo texto: no cambia la rutina elegida."""
        run = self.run
        activa = run is not None and self.lanzada is not None and self._running
        # Mientras corre, el selector está bloqueado: el aviso ocupa el sitio de la descripción, para que la tabla
        # de Seguimiento tenga más alto. Al terminar vuelve la descripción.
        if activa:
            self.desc.pack_forget()
        elif not self.desc.winfo_manager():
            self.desc.pack(anchor="w", pady=(8, 2), **({'before': self.running_note}
                                                     if self.running_note.winfo_manager() else {}))
        if run is None or self.lanzada is None:
            self.running_note.pack_forget()
            return
        otra = self.current_script() is not run.script
        self.running_note.configure(
            text=indicadores.aviso_scripts(run.script.nombre, self.origen, self.lanzada, activa, self.terminada, otra),
            style='Running.TLabel' if activa else 'Hint.TLabel')
        if not self.running_note.winfo_manager():
            self.running_note.pack(anchor='w', pady=(8, 2))

    def retry_failed(self):
        if not self.run or not self.run.fallidos:
            return
        previous = self.run
        options = {'parallel': previous.paralelo, 'batch': previous.por_tanda, 'cycles': previous.ciclos,
                   'pause': previous.pausa_ciclos,
                   'preflight': previous.validar, 'retries': previous.reintentos, 'retry_pause': previous.pausa_reintentos}
        try:
            self.launch(previous.script, previous.fallidos, previous.params, options)
        except (OSError, ValueError) as e:
            messagebox.showerror(TITLE, str(e), parent=self.app.root)

    def stop(self):
        if self.run:
            self.run.detener()
            self.status.config(text='Deteniendo; la acción actual y la limpieza reversible deben terminar…')

    def validate_now(self):
        script, serials = self.current_script(), self.app.targets()
        if not script or not serials or self._running or self._checking:
            return
        self._checking = True
        self.run_button.configure(state='disabled')
        self.status.config(text='Comprobando conexión, pantalla y aplicación…')
        def work():
            try:
                self.app.ctrl.refresh()
                items = self.app.ctrl.each(serials, lambda serial: motor.preflight(self.app.ctrl, serial, script))
                return {'results': [item if isinstance(item, dict) else {'serie': serial, 'ok': False,
                        'checks': [{'ok': False, 'detalle': str(item)}]} for serial, item in items.items()]}
            except Exception as e:
                return {'error': str(e)}
        self.app.bg(work, done=self.validation_done)

    def release_validation(self):
        if self._checking:
            self._checking = False
            if not self._running:
                self.run_button.configure(state='normal')

    def validation_done(self, outcome):
        self.release_validation()
        self.views.select(self.execution_view)
        if 'error' in outcome:
            self.status.config(text='No se pudo completar la validación: '+outcome['error'])
            return
        results = outcome['results']
        self.phones.delete(*self.phones.get_children())
        for result in results:
            detail = '; '.join(c['detalle'] for c in result['checks'] if not c['ok']) or 'Todas las comprobaciones pasaron'
            self.phones.insert('', 'end', iid=result['serie'], text=self.app.ctrl.display_name(result['serie']),
                               values=('Listo' if result['ok'] else 'Revisar', '—', detail))
        self.status.config(text=f"Validación: {sum(r['ok'] for r in results)} de {len(results)} teléfonos listos.")

    def phone_row(self, serial):
        if not self.run or not self.phones.exists(serial):
            return
        stage = self.run.avances.get(serial, {})
        paso = stage.get('paso', '')
        intento = self.run.intentos.get(serial, 0)
        if intento:
            paso = f'Intento {intento}/{self.run.reintentos+1} · {paso}'
        self.phones.item(serial, values=(self.run.estado.get(serial, 'Pendiente'), self.run.ciclo, paso))
        if self.run.ciclos:
            self.progress['value'] = min(100, sum(self.run.completados.values()) / (self.run.ciclos*len(self.run.serials))*100)

    def on_event(self, kind, data):
        if kind == 'log':
            self.app.log(data, origen='script')  # «Scripts» en el filtro del Registro (auditoría 15)
        elif kind == 'fila':
            self.add_row(data)
        elif kind == 'estado':
            self.phone_row(data[0])
        elif kind == 'progreso':
            self.phone_row(data['serie'])
            total = '∞' if self.run.ciclos == 0 else str(self.run.ciclos)
            vuelta = 'Etapa' if getattr(self.run, 'es_secuencia', False) else 'Ciclo'
            self.status.config(text=f"{vuelta} {data['ciclo']}/{total} · Intento {data.get('intento', 1)}/{self.run.reintentos+1} · {self.app.ctrl.display_name(data['serie'])} · {data['paso']}")
        elif kind == 'ciclo':
            total = '∞' if data['total'] == 0 else str(data['total'])
            vuelta = 'Etapa' if getattr(self.run, 'es_secuencia', False) else 'Ciclo'
            text = f"{vuelta} {data['actual']}/{total}"
            if data.get('pausa'):
                text += f" · Pausa de {data['segundos']:g} s; Detener cancela la espera."
            self.status.config(text=text)
        elif kind == 'fin':
            self._running = False
            if getattr(self.app, 'ocupacion', None) is not None:
                self.app.ocupacion.soltar(self)  # auditoría 19: los teléfonos quedan libres
            self.progress.stop()
            self.progress.configure(mode='determinate', value=100)
            self.status.config(text=data)
            self.combo.configure(state='readonly')
            self.run_button.configure(state='normal')
            self.stop_button.configure(state='disabled')
            self.retry_button.configure(state='normal' if self.run.fallidos else 'disabled')
            if self.scheduled_task_id:
                try:
                    self.store.update_task(self.scheduled_task_id, resultado=data)
                except OSError as e:
                    self.app.log('No se pudo guardar el resultado de la tarea: '+str(e))
                self.scheduled_task_id = None
            self.terminada = datetime.now()
            self.show_running_note()
            self.refresh_schedule_window()

    def add_row(self, row):
        new = [k for k in row if k not in self.columnas]
        if new:
            values = {i: self.table.item(i, 'values') for i in self.table.get_children()}
            old = list(self.table['columns'])
            self.columnas += new
            self.table['columns'] = self.columnas
            for col in self.columnas:
                self.table.heading(col, text=col)
                self.table.column(col, width=self.text_width(col), anchor='w', stretch=False)
            for item, vals in values.items():
                padded = dict(zip(old, vals))
                self.table.item(item, values=[padded.get(c, '') for c in self.columnas])
        self.table.insert('', 'end', values=[str(row.get(c, '')).strip() for c in self.columnas])
        children = self.table.get_children()
        if len(children) > 2000:
            self.table.delete(*children[:-2000])
        for col in self.columnas:
            width = self.text_width(row.get(col, ''))
            if width > int(self.table.column(col, 'width')):
                self.table.column(col, width=width)

    def text_width(self, text, limit=320):
        if not hasattr(self, '_font'):
            self._font = tkfont.Font(font=theme.FONT_SMALL)
        return min(limit, max(60, self._font.measure(str(text))+18))

    def copy_table(self):
        rows = [self.columnas] + [self.table.item(i, 'values') for i in self.table.get_children()]
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append('\n'.join('\t'.join(map(str, row)) for row in rows))
        self.app.log(f'Tabla copiada: {len(rows)-1} filas.')

    def export_table(self):
        if not self.columnas:
            return
        path = filedialog.asksaveasfilename(parent=self.app.root, title='Exportar tabla', defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if path:
            try:
                with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                    writer = csv.writer(f, delimiter=';')
                    writer.writerow(self.columnas)
                    for item in self.table.get_children():
                        values = self.table.item(item, 'values')
                        writer.writerow(["'"+v if str(v).startswith(('=', '+', '-', '@')) else v for v in values])
            except OSError as e:
                messagebox.showerror(TITLE, str(e), parent=self.app.root)
