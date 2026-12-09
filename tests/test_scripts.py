"""Pruebas sin acciones sobre teléfonos: python -B -m unittest discover -s tests -v."""
import copy
import json
import queue
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core import config, motor
from core.script_store import RunHistory, ScriptStore
from core.ui_script_tools import ScriptTools


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.base = (Path(__file__).resolve().parents[1] / '.preparacion-pruebas' / 'tests').resolve()
        self.base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=self.base)
        self.root = Path(self.temp.name).resolve()
        self.cfg = {'script_history_dir': str(self.root/'history'), 'capture_dir': str(self.root/'capturas'),
                    'script_captura_error': False}

    def tearDown(self):
        assert self.root.is_relative_to(self.base)
        self.temp.cleanup()


class FakeCtrl:
    def __init__(self, serials=('a', 'b'), locked=False):
        self.serials = list(serials)
        self.locked = locked
        self.adb = SimpleNamespace(shell=Mock(side_effect=self.shell))

    def ready(self):
        return self.serials

    def refresh(self):
        return []

    def label(self, serial):
        return 'Equipo '+serial

    display_name = label

    def shell(self, serial, command, **kwargs):
        if command == 'dumpsys power':
            return 'mWakefulness=Awake'
        if command == 'dumpsys window policy':
            return 'KeyguardServiceDelegate\n showing='+str(self.locked).lower()
        if command.startswith('pm list packages'):
            return 'package:com.instagram.android'
        return ''


def routine(fn, package=''):
    return SimpleNamespace(archivo='prueba.py', nombre='Prueba', validar=lambda p: None,
                           paquete=package, modulo=SimpleNamespace(ejecutar=fn))


class EngineTests(WorkspaceCase):
    def run_job(self, fn, **kwargs):
        events = []
        ctrl = kwargs.pop('ctrl', FakeCtrl())
        script = routine(fn)
        run = motor.Ejecucion(ctrl, self.cfg, script, ctrl.ready(), {'lista': ['x']},
                              validar=kwargs.pop('validar', False), on_event=lambda *e: events.append(e), **kwargs)
        run.start().thread.join(3)
        self.assertFalse(run.activa)
        return run, events

    def test_finite_cycles_and_history(self):
        calls = []
        run, events = self.run_job(lambda tel, p: calls.append(tel.serie) or [{'resultado': 'ok'}], ciclos=3)
        self.assertEqual(calls, ['a', 'b']*3)
        self.assertEqual(run.completados, {'a': 3, 'b': 3})
        self.assertEqual(run.fallidos, [])
        history = RunHistory.list(self.cfg['script_history_dir'])[0]
        self.assertEqual(history['estado'], 'terminada')
        self.assertEqual(history['ciclo'], 3)
        rows = [json.loads(l) for l in (run.historial.folder/'resultados.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual([r['ciclo'] for r in rows], [1, 1, 2, 2, 3, 3])
        self.assertEqual(events[-1][0], 'fin')

    def test_continuous_stop_cancels_long_pause(self):
        paused = threading.Event()
        run = motor.Ejecucion(FakeCtrl(), self.cfg, routine(lambda t, p: []), ['a', 'b'], {},
                              ciclos=0, pausa_ciclos=3600, validar=False,
                              on_event=lambda k, d: paused.set() if k == 'ciclo' and d.get('pausa') else None)
        run.start()
        self.assertTrue(paused.wait(2))
        started = time.monotonic()
        run.detener()
        run.thread.join(1)
        self.assertFalse(run.activa)
        self.assertLess(time.monotonic()-started, 1)
        self.assertEqual(run.ciclo, 1)
        self.assertIn('detenida', run.resumen)

    def test_failed_phone_is_not_repeated(self):
        calls = []
        def fn(tel, p):
            calls.append(tel.serie)
            return [{'estado': 'error' if tel.serie == 'a' else 'correcto', 'notas': 'fallo simulado' if tel.serie == 'a' else ''}]
        run, _ = self.run_job(fn, ciclos=3)
        self.assertEqual(calls, ['a', 'b', 'b', 'b'])
        self.assertEqual(run.fallidos, ['a'])
        self.assertEqual(run.completados['b'], 3)
        self.assertIn('con errores', run.resumen)

    def test_all_failed_exits_continuous(self):
        run, _ = self.run_job(lambda tel, p: [{'estado': 'bloqueado'}], ciclos=0, pausa_ciclos=1)
        self.assertEqual(run.ciclo, 1)
        self.assertEqual(set(run.fallidos), {'a', 'b'})

    def test_params_are_fresh_every_cycle(self):
        lengths = []
        def fn(tel, p):
            p['lista'].append('nuevo')
            lengths.append(len(p['lista']))
            return []
        run, _ = self.run_job(fn, ciclos=2)
        self.assertEqual(lengths, [2]*4)
        self.assertEqual(run.params, {'lista': ['x']})

    def test_parallel_phones(self):
        barrier = threading.Barrier(2)
        def fn(tel, p):
            barrier.wait(timeout=1)
            return []
        run, _ = self.run_job(fn, paralelo=True)
        self.assertEqual(run.fallidos, [])
        self.assertEqual(run.completados, {'a': 1, 'b': 1})

    def test_preflight_blocks_before_script(self):
        fn = Mock(return_value=[])
        run, events = self.run_job(fn, ctrl=FakeCtrl(locked=True), validar=True)
        fn.assert_not_called()
        self.assertEqual(set(run.fallidos), {'a', 'b'})
        self.assertTrue(any(k == 'validacion' for k, _ in events))

    def test_action_progress(self):
        def fn(tel, p):
            tel._shell('input tap 1 2')
            return []
        run, events = self.run_job(fn)
        steps = [d for k, d in events if k == 'progreso']
        self.assertTrue(any(d['paso'] == 'Tocando un control' and d['acciones'] == 1 for d in steps))

    def test_reject_cycles_and_nonfinite_pause(self):
        for cycles, pause in [(-1, 1), ('2.5', 1), (0, 0), (2, float('nan')), (2, float('inf')), (True, 1)]:
            with self.subTest(cycles=cycles, pause=pause), self.assertRaises(ValueError):
                motor.validar_ciclos(cycles, pause)

    def test_history_csv_unicode_and_formula_text(self):
        run, _ = self.run_job(lambda tel, p: [{'texto': '=1+1', 'nombre': 'Teléfono ñ'}])
        file = self.root/'export.csv'
        RunHistory.export_csv(run.historial.folder, file)
        text = file.read_text(encoding='utf-8-sig')
        self.assertIn("'=1+1", text)
        self.assertIn('Teléfono ñ', text)


class StorageScheduleTests(WorkspaceCase):
    def task(self, **changes):
        return {'script': 'prueba.py', 'hora': '09:00', 'dias': [], 'params': {}, 'options': {}, 'series': [], **changes}

    def test_presets_and_schedules_survive_each_other(self):
        store = ScriptStore(self.root/'options.json')
        task = store.put_task(self.task())
        store.save_preset('prueba.py', {'cuentas': ['ana']}, {'cycles': 0, 'pause': 30})
        fresh = ScriptStore(store.path)
        self.assertEqual(fresh.tasks()[0]['id'], task['id'])
        self.assertEqual(fresh.preset('prueba.py')['params']['cuentas'], ['ana'])
        fresh.update_task(task['id'], activa=False)
        self.assertFalse(ScriptStore(store.path).tasks()[0]['activa'])

    def test_corrupt_file_is_preserved(self):
        file = self.root/'options.json'
        file.write_text('{bad', encoding='utf-8')
        store = ScriptStore(file)
        self.assertTrue(store.problem)
        self.assertTrue(list(self.root.glob('options.json.danado-*')))

    def test_invalid_schedule_is_rejected(self):
        store = ScriptStore(self.root/'options.json')
        for task in (self.task(hora='25:00'), self.task(dias=[8]), self.task(script='../escape.py'), self.task(activa='false')):
            with self.assertRaises(ValueError):
                store.put_task(task)

    def test_schedule_runs_once_per_day(self):
        class Tools(ScriptTools):
            pass
        tools = Tools()
        tools.store = ScriptStore(self.root/'options.json')
        task = tools.store.put_task(self.task())
        tools.app = SimpleNamespace(closing=False, root=Mock(), log=Mock())
        tools._running = tools._checking = False
        tools.refresh_schedule_window = Mock()
        tools.run_schedule = Mock()
        with patch('core.ui_script_tools.datetime') as clock:
            clock.now.return_value = datetime(2026, 11, 5, 9, 3)
            tools.tick_schedules()
            tools.tick_schedules()
        tools.run_schedule.assert_called_once()
        self.assertEqual(tools.store.tasks()[0]['ultima'], '2026-11-05 09:03')

    def test_busy_schedule_is_skipped_without_repeating(self):
        class Tools(ScriptTools):
            pass
        tools = Tools()
        tools.store = ScriptStore(self.root/'options.json')
        tools.store.put_task(self.task())
        tools.app = SimpleNamespace(closing=False, root=Mock(), log=Mock())
        tools._running, tools._checking = True, False
        tools.refresh_schedule_window = Mock()
        tools.run_schedule = Mock()
        with patch('core.ui_script_tools.datetime') as clock:
            clock.now.return_value = datetime(2026, 11, 5, 9, 1)
            tools.tick_schedules()
            tools._running = False
            tools.tick_schedules()
        tools.run_schedule.assert_not_called()
        self.assertIn('Omitida', tools.store.tasks()[0]['resultado'])


class UITests(WorkspaceCase):
    def test_modes_and_saved_options(self):
        import tkinter as tk
        from tkinter import ttk
        from core import theme
        from core.ui_scripts import ScriptsTab, MODES
        root = tk.Tk()
        root.withdraw()
        try:
            theme.apply(root)
            cfg = config.load()
            cfg.update(script_settings_file=str(self.root/'settings.json'), script_history_dir=str(self.root/'history'))
            app = SimpleNamespace(root=root, nb=ttk.Notebook(root), cfg=cfg, ctrl=FakeCtrl(), scroll_tabs=[],
                                  targets=lambda: ['a'], log=Mock(), closing=False, events=queue.Queue())
            panel = ScriptsTab(app)
            panel.combo.set('Ronda Instagram (prueba reversible)')
            panel.show_script()
            panel.mode.set(MODES[2])
            panel.mode_changed()
            self.assertEqual(panel.read_options()['cycles'], 0)
            panel.cycle_pause.delete(0, 'end')
            panel.cycle_pause.insert(0, '45')
            panel.save_current()
            panel.show_script()
            self.assertEqual(panel.mode.get(), MODES[2])
            self.assertEqual(panel.read_options()['pause'], 45)
            panel.mode.set(MODES[1])
            panel.mode_changed()
            panel.cycle_count.set(0)
            with self.assertRaises(ValueError):
                panel.read_options()
        finally:
            root.destroy()

    def test_schedule_window_script_mode_and_profile(self):
        """9-12-2026: «Programar rutina» elige script, modo de los teléfonos y perfil; el formato guardado no cambia."""
        import tkinter as tk
        from tkinter import ttk
        from core import theme
        from core.ui_scripts import ScriptsTab
        root = tk.Tk()
        root.withdraw()

        def widgets(w):
            for c in w.winfo_children():
                yield c
                yield from widgets(c)

        def dialogo():
            return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]

        def rellenar(win, script, perfil, modo, tanda=None, nombre=None):
            combos = [w for w in widgets(win) if isinstance(w, ttk.Combobox)]  # script, perfil, modo
            combos[0].set(script)
            combos[0].event_generate('<<ComboboxSelected>>')
            vistos.append(combos[1].get())
            self.assertEqual(combos[1].cget('values'), ('santiagoealcala', 'neofitafer', 'warrieta.gomez', 'loginproject'))
            combos[1].set(perfil)
            entradas = [w for w in widgets(win) if type(w) is ttk.Entry]  # nombre, hora
            if nombre is not None:
                entradas[0].delete(0, 'end')
                entradas[0].insert(0, nombre)
            combos[2].set(modo)
            combos[2].event_generate('<<ComboboxSelected>>')
            if tanda is not None:
                spin = next(w for w in widgets(win) if isinstance(w, ttk.Spinbox))
                spin.set(tanda)
            next(w for w in widgets(win) if isinstance(w, ttk.Button) and w.cget('text') == 'Guardar horario').invoke()

        vistos = []
        try:
            theme.apply(root)
            cfg = config.load()
            cfg.update(script_settings_file=str(self.root/'settings.json'), script_history_dir=str(self.root/'history'))
            app = SimpleNamespace(root=root, nb=ttk.Notebook(root), cfg=cfg, ctrl=FakeCtrl(), scroll_tabs=[],
                                  targets=lambda: ['a'], log=Mock(), closing=False, events=queue.Queue())
            panel = ScriptsTab(app)
            panel.combo.set('Envío de mensaje')  # lo elegido en la pestaña ya no manda
            panel.show_script()
            with patch('core.ui_script_tools.messagebox') as aviso:
                panel.edit_schedule()
                rellenar(dialogo(), 'Ronda Instagram', 'ana.uno, beto.dos', 'En tandas de', 10)
                aviso.showerror.assert_not_called()
            self.assertEqual(vistos[-1], 'santiagoealcala')  # tarea nueva: el primero de la lista
            tarea = panel.store.tasks()[0]
            self.assertEqual(tarea['script'], 'ronda_instagram.py')
            self.assertEqual(tarea['nombre'], 'Ronda Instagram')
            self.assertEqual(tarea['params']['cuentas'], ['ana.uno', 'beto.dos'])
            self.assertEqual((tarea['options']['parallel'], tarea['options']['batch']), (True, 10))
            self.assertEqual(tarea['series'], [])
            # Editar: otro script, todos a la vez; el resultado viejo se borra.
            panel.store.update_task(tarea['id'], resultado='viejo')
            with patch('core.ui_script_tools.messagebox') as aviso:
                panel.edit_schedule(panel.store.tasks()[0])
                rellenar(dialogo(), 'Envío de mensaje', 'loginproject', 'Todos a la vez')
                aviso.showerror.assert_not_called()
            tarea = panel.store.tasks()[0]
            self.assertEqual(tarea['script'], 'envio_de_mensaje.py')
            self.assertEqual(tarea['nombre'], 'Envío de mensaje')
            self.assertEqual(tarea['params']['perfil'], 'loginproject')
            self.assertNotIn('cuentas', tarea['params'])
            self.assertEqual((tarea['options']['parallel'], tarea['options']['batch']), (True, 0))
            self.assertEqual(tarea['resultado'], '')
            # Perfil vacío: no se guarda.
            with patch('core.ui_script_tools.messagebox') as aviso:
                panel.edit_schedule(panel.store.tasks()[0])
                rellenar(dialogo(), 'Envío de mensaje', '', 'Uno a la vez', nombre='Mi tarea')
                aviso.showerror.assert_called_once()
            self.assertEqual(panel.store.tasks()[0]['params']['perfil'], 'loginproject')
            self.assertEqual(vistos[-1], 'loginproject')  # al editar, el perfil que tenía la tarea
            # La lista muestra script, perfil y modo.
            panel.open_schedules()
            fila = panel.schedule_tree.item(tarea['id'])['values']
            self.assertEqual(fila[:3], ['Envío de mensaje', 'loginproject', 'Todos a la vez'])
            # Pestaña Scripts: «Perfil» con los predeterminados y otro escrito a mano.
            panel.combo.set('Envío de mensaje')
            panel.show_script(use_saved=False)
            campo = panel.campos['perfil'][0]
            self.assertIsInstance(campo, ttk.Combobox)
            self.assertEqual(campo.cget('values')[0], 'santiagoealcala')
            campo.set('neofitafer')
            self.assertEqual(panel.read_params()['perfil'], 'neofitafer')
            campo.set('otro.perfil')
            self.assertEqual(panel.read_params()['perfil'], 'otro.perfil')
            # «Cuentas a recorrer»: sigue siendo lista y se añaden predeterminados sin repetir.
            panel.combo.set('Ronda Instagram')
            panel.show_script(use_saved=False)
            texto = panel.campos['cuentas'][0]
            panel.anadir_perfil(texto, 'neofitafer')
            panel.anadir_perfil(texto, 'neofitafer')
            panel.anadir_perfil(texto, 'loginproject')
            self.assertEqual(panel.read_params()['cuentas'], ['warrieta.gomez', 'neofitafer', 'loginproject'])
            boton = next(w for w in widgets(panel.params_frame) if isinstance(w, ttk.Button) and w.cget('text') == 'Añadir')
            boton.invoke()  # el elegido por defecto: santiagoealcala
            self.assertEqual(panel.read_params()['cuentas'][-1], 'santiagoealcala')
            # Envío de mensaje: la pestaña vuelve sola a «en paralelo» y la ejecución va siempre todos a la vez.
            panel.phone_mode.set('uno')
            panel.phone_mode_changed()
            self.assertEqual(panel.phone_mode.get(), 'uno')  # Ronda Instagram: se respeta
            panel.combo.set('Envío de mensaje')
            panel.show_script(use_saved=False)
            for modo in ('uno', 'tandas'):
                panel.phone_mode.set(modo)
                panel.phone_mode_changed()
                self.assertEqual(panel.phone_mode.get(), 'todos')
            envio = panel.current_script()
            with patch('core.ui_scripts.motor.Ejecucion') as ejecucion:
                panel.crear_ejecucion(envio, ['a', 'b'], {}, {'parallel': False, 'batch': 10, 'cycles': 1})
                self.assertIs(ejecucion.call_args.args[5], True)  # paralelo
                self.assertEqual(ejecucion.call_args.kwargs['por_tanda'], 0)
            self.assertIn('todos los teléfonos a la vez', app.log.call_args.args[0])
            # En «Programar rutina», con Envío el modo queda en «Todos a la vez» y bloqueado.
            panel.edit_schedule()
            win = dialogo()
            combos = [w for w in widgets(win) if isinstance(w, ttk.Combobox)]
            combos[0].set('Envío de mensaje')
            combos[0].event_generate('<<ComboboxSelected>>')
            self.assertEqual(combos[2].get(), 'Todos a la vez')
            self.assertIn('disabled', combos[2].state())
            combos[0].set('Ronda Instagram')
            combos[0].event_generate('<<ComboboxSelected>>')
            self.assertNotIn('disabled', combos[2].state())
            win.destroy()
        finally:
            root.destroy()


class HorarioFormTests(unittest.TestCase):
    def setUp(self):
        from core import horario_form
        self.h = horario_form
        self.ronda = SimpleNamespace(parametros={'cuentas': ['x'], 'posts_a_ver': 5})
        self.envio = SimpleNamespace(parametros={'red': 'Instagram', 'perfil': 'loginproject'})
        self.otro = SimpleNamespace(parametros={'solo_tocables': False})

    def test_modo_ida_y_vuelta(self):
        h = self.h
        base = {'cycles': 2, 'retries': 1}
        for modo, tanda, esperado in ((h.TODOS, 10, (True, 0)), (h.TANDAS, 7, (True, 7)), (h.UNO, 10, (False, 0))):
            o = h.con_modo(base, modo, tanda)
            self.assertEqual((o['parallel'], o['batch']), esperado)
            self.assertEqual(o['cycles'], 2)
            self.assertEqual(h.modo_de(o)[0], modo)
        self.assertEqual(h.texto_modo({'parallel': True, 'batch': 10}), 'De 10 en 10')
        self.assertEqual(h.modo_de({}), (h.UNO, 10))
        for malo in ('0', 'x', '-1'):
            with self.assertRaises(ValueError):
                h.con_modo({}, h.TANDAS, malo)

    def test_perfil_en_su_parametro(self):
        h = self.h
        self.assertEqual(h.con_perfil(self.ronda, {}, 'a, b\nc')['cuentas'], ['a', 'b', 'c'])
        self.assertEqual(h.perfil_de(self.ronda, {'cuentas': ['a', 'b']}), 'a, b')
        self.assertEqual(h.con_perfil(self.envio, {'red': 'Facebook'}, ' 615 ')['perfil'], '615')
        self.assertEqual(h.con_perfil(self.otro, {'solo_tocables': True}, ''), {'solo_tocables': True})
        self.assertIsNone(h.campo_perfil(self.otro))
        with self.assertRaises(ValueError):
            h.con_perfil(self.envio, {}, '  ')

    def test_forzar_modo_envio(self):
        h = self.h
        envio = SimpleNamespace(archivo='envio_de_mensaje.py')
        for options in ({'parallel': False, 'batch': 0, 'cycles': 1}, {'parallel': True, 'batch': 10, 'cycles': 1}):
            o, cambiado = h.forzar_modo(envio, options)
            self.assertTrue(cambiado)
            self.assertEqual((o['parallel'], o['batch'], o['cycles']), (True, 0, 1))
        o, cambiado = h.forzar_modo(envio, {'parallel': True, 'batch': 0})
        self.assertFalse(cambiado)
        otro = {'parallel': False, 'batch': 5}
        self.assertEqual(h.forzar_modo(SimpleNamespace(archivo='ronda_instagram.py'), otro), (otro, False))

    def test_envio_solo_todos_a_la_vez(self):
        h = self.h
        envio = SimpleNamespace(archivo='envio_de_mensaje.py')
        h.revisar_modo(envio, h.TODOS)
        h.revisar_modo(SimpleNamespace(archivo='ronda_completa.py'), h.TANDAS)
        for modo in (h.TANDAS, h.UNO):
            with self.assertRaises(ValueError):
                h.revisar_modo(envio, modo)

    def test_base_de_configuracion_guardada(self):
        params, options = self.h.base_de(self.ronda, {'params': {'posts_a_ver': 9, 'viejo': 1}, 'options': {'batch': 5}})
        self.assertEqual(params, {'cuentas': ['x'], 'posts_a_ver': 9})
        self.assertEqual(options, {'batch': 5})
        self.assertEqual(self.h.base_de(self.ronda, None), ({'cuentas': ['x'], 'posts_a_ver': 5}, {}))


if __name__ == '__main__':
    unittest.main()
