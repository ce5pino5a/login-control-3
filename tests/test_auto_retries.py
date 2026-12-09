"""Reintentos por dispositivo con fallos simulados; no usa teléfonos reales."""
import collections
import json
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from core import config,motor

ROOT=Path(__file__).resolve().parents[1]
class Ctrl:
    def __init__(self,serials=('a','b')):
        self.serials=list(serials);self.refresh=Mock()
        self.adb=SimpleNamespace(shell=Mock(side_effect=lambda s,c,**kw:'mWakefulness=Awake' if c=='dumpsys power' else 'showing=false'))
    def ready(self):return self.serials
    def label(self,s):return 'Equipo '+s
    display_name=label

class RetryTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.preparacion-pruebas/tests';base.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.temp.name)
        self.cfg={'script_history_dir':str(self.root/'history'),'script_captura_error':False}
    def tearDown(self):self.temp.cleanup()
    def make(self,fn,serials=('a','b'),script=None,params=None,**kw):
        ctrl=kw.pop('ctrl',Ctrl(serials))
        script=script or SimpleNamespace(nombre='Prueba',archivo='prueba.py',paquete='',validar=lambda p:None,modulo=SimpleNamespace(ejecutar=fn))
        events=[]
        run=motor.Ejecucion(ctrl,self.cfg,script,serials,params or {},validar=kw.pop('validar',False),
                            reintentos=kw.pop('reintentos',2),pausa_reintentos=kw.pop('pausa_reintentos',1),
                            on_event=lambda k,d:events.append((k,d)),**kw)
        run.stop.wait=Mock(return_value=False)
        return run,events
    def finish(self,run):
        run.start().thread.join(3);self.assertFalse(run.activa)
    def test_only_failed_phone_is_repeated(self):
        calls=[]
        def fn(t,p):
            calls.append(t.serie)
            if t.serie=='a' and calls.count('a')==1:raise motor.NoEncontrado('pestaña no activada')
            return [{'estado':'correcto'}]
        run,_=self.make(fn);self.finish(run)
        self.assertEqual(calls,['a','b','a'])
        self.assertEqual(run.fallidos,[]);self.assertEqual(run.completados,{'a':1,'b':1})
        self.assertEqual(run.intentos,{'a':2,'b':1})
        manifest=json.loads((run.historial.folder/'ejecucion.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['options']['retries'],2);self.assertEqual(manifest['fallidos'],[])
    def test_two_additional_attempts_are_bounded(self):
        calls=collections.Counter()
        def fn(t,p):
            calls[t.serie]+=1
            if t.serie=='a':raise RuntimeError('fallo temporal')
            return []
        run,_=self.make(fn);self.finish(run)
        self.assertEqual(calls,{'a':3,'b':1});self.assertEqual(run.fallidos,['a'])
    def test_second_retry_can_recover(self):
        calls=collections.Counter()
        def fn(t,p):
            calls[t.serie]+=1
            if t.serie=='a' and calls['a']<3:raise motor.NoEncontrado('esperando')
            return []
        run,_=self.make(fn);self.finish(run)
        self.assertFalse(run.errores);self.assertEqual(run.completados,{'a':1,'b':1})
    def test_parallel_retries_do_not_repeat_good_phone_or_overlap(self):
        calls=collections.Counter();active=collections.Counter();lock=threading.Lock();barrier=threading.Barrier(3)
        overlaps=[]
        def fn(t,p):
            with lock:
                calls[t.serie]+=1;active[t.serie]+=1
                if active[t.serie]>1:overlaps.append(t.serie)
                n=calls[t.serie]
            try:
                if n==1:barrier.wait(1)
                if n<{'a':3,'b':2,'c':1}[t.serie]:raise RuntimeError('temporal')
                return []
            finally:
                with lock:active[t.serie]-=1
        run,_=self.make(fn,serials=('a','b','c'),paralelo=True);self.finish(run)
        self.assertEqual(calls,{'a':3,'b':2,'c':1});self.assertFalse(overlaps)
        self.assertEqual(run.completados,{'a':1,'b':1,'c':1})
    def test_disabled_does_not_retry(self):
        fn=Mock(side_effect=motor.NoEncontrado('fallo'))
        run,_=self.make(fn,serials=('a',),reintentos=0);self.finish(run)
        self.assertEqual(fn.call_count,1)
    def test_blocked_and_pending_reversal_are_not_retried(self):
        for fila in ({'estado':'bloqueado','notas':'Instagram pide verificar la cuenta'},
                     {'estado':'error','notas':'REVERSIÓN PENDIENTE'}):
            fn=Mock(return_value=[fila]);run,_=self.make(fn,serials=('a',));self.finish(run)
            self.assertEqual(fn.call_count,1)
        fn=Mock(side_effect=motor.NoReintentable('requiere revisión'))
        run,_=self.make(fn,serials=('a',));self.finish(run);self.assertEqual(fn.call_count,1)
    def test_programming_error_is_not_retried(self):
        fn=Mock(side_effect=ValueError('parámetro no válido'))
        run,_=self.make(fn,serials=('a',));self.finish(run);self.assertEqual(fn.call_count,1)
    def test_instagram_retries_only_failed_account(self):
        script=motor.Script(str(ROOT/'scripts/ronda_instagram.py'));calls=[]
        def fn(t,p):
            calls.append(list(p['cuentas']))
            return [{'cuenta':c,'estado':'error' if c=='beto' and len(calls)==1 else 'correcto','notas':'pestaña'} for c in p['cuentas']]
        script.modulo.ejecutar=fn
        params={**script.parametros,'cuentas':['ana','beto']}
        run,_=self.make(fn,serials=('a',),script=script,params=params);self.finish(run)
        self.assertEqual(calls,[['ana','beto'],['beto']]);self.assertFalse(run.fallidos)
        self.assertEqual([r['intento'] for r in run.filas],[1,1,2])
        self.assertEqual(run.params['cuentas'],['ana','beto'])
    def test_stop_interrupts_retry_wait(self):
        waiting=threading.Event();fn=Mock(side_effect=motor.NoEncontrado('temporal'))
        script=SimpleNamespace(nombre='Prueba',archivo='prueba.py',paquete='',validar=lambda p:None,modulo=SimpleNamespace(ejecutar=fn))
        run=motor.Ejecucion(Ctrl(('a',)),self.cfg,script,['a'],{},validar=False,reintentos=2,pausa_reintentos=300,
                            on_event=lambda k,d:waiting.set() if k=='progreso' and 'Reintento' in d['paso'] else None)
        run.start();self.assertTrue(waiting.wait(2));start=time.monotonic();run.detener();run.thread.join(1)
        self.assertFalse(run.activa);self.assertLess(time.monotonic()-start,1);self.assertEqual(fn.call_count,1)
    def test_initial_connection_refresh_can_recover(self):
        ctrl=Ctrl(('a',));ctrl.refresh.side_effect=[RuntimeError('conexión temporal'),None]
        fn=Mock(return_value=[]);run,_=self.make(fn,serials=('a',),ctrl=ctrl);self.finish(run)
        fn.assert_called_once();self.assertFalse(run.fallidos)
    def test_disconnected_phone_can_reconnect_without_repeating_good_phone(self):
        ctrl=Ctrl(('b',));calls=[]
        def refresh():
            if ctrl.refresh.call_count>=2:ctrl.serials=['a','b']
        ctrl.refresh.side_effect=refresh
        run,_=self.make(lambda t,p:calls.append(t.serie) or [],serials=('a','b'),ctrl=ctrl);self.finish(run)
        self.assertEqual(calls,['b','a']);self.assertFalse(run.fallidos)
    def test_preflight_is_repeated_before_retry(self):
        fn=Mock(side_effect=[RuntimeError('temporal'),[]]);ctrl=Ctrl(('a',))
        run,events=self.make(fn,serials=('a',),ctrl=ctrl,validar=True);self.finish(run)
        self.assertEqual(len([e for e in events if e[0]=='validacion']),2)
    def test_failed_continuous_run_still_terminates_after_retry_budget(self):
        fn=Mock(side_effect=RuntimeError('temporal'))
        run,_=self.make(fn,serials=('a',),ciclos=0,pausa_ciclos=1);self.finish(run)
        self.assertEqual(run.ciclo,1);self.assertEqual(fn.call_count,3)
    def test_retry_budget_resets_for_each_cycle(self):
        calls=collections.Counter()
        def fn(t,p):
            calls[t.serie]+=1
            if t.serie=='a' and calls['a']%2:raise RuntimeError('temporal')
            return []
        run,_=self.make(fn,ciclos=2);self.finish(run)
        self.assertEqual(calls,{'a':4,'b':2});self.assertEqual(run.completados,{'a':2,'b':2})
    def test_invalid_retry_configuration_is_rejected(self):
        for n,delay in ((3,5),(-1,5),(True,5),(1,0),(1,float('inf')),(1,float('nan'))):
            with self.assertRaises(ValueError):motor.validar_reintentos(n,delay)
    def test_ui_options_are_persisted_and_passed_to_engine(self):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        from core import theme
        from core.ui_scripts import ScriptsTab
        root=tk.Tk();root.withdraw()
        try:
            theme.apply(root)
            cfg=config.load();cfg.update(self.cfg,script_settings_file=str(self.root/'settings.json'))
            app=SimpleNamespace(root=root,nb=ttk.Notebook(root),cfg=cfg,ctrl=Ctrl(('a',)),scroll_tabs=[],
                                log=Mock(),closing=False,events=queue.Queue(),targets=lambda:['a'])
            panel=ScriptsTab(app)
            self.assertEqual(panel.read_options()['retries'],2)
            panel.auto_retries.set('0');panel.retries_changed()
            self.assertEqual(str(panel.retry_pause['state']),'disabled')
            panel.set_options({'retries':1,'retry_pause':12})
            panel.save_current();panel.show_script()
            self.assertEqual(panel.read_options()['retries'],1)
            self.assertEqual(panel.read_options()['retry_pause'],12)
            with patch.object(motor.Ejecucion,'start',autospec=True) as start:
                run=panel.launch(panel.current_script(),['a'],panel.read_params(),panel.read_options())
                self.assertEqual(run.reintentos,1);self.assertEqual(run.pausa_reintentos,12)
                start.assert_called_once_with(run)
        finally:root.destroy()

    def test_invalid_preparation_hook_does_not_trigger_another_attempt(self):
        fn=Mock(side_effect=RuntimeError('temporal'));run,_=self.make(fn,serials=('a',))
        run.script.modulo.parametros_reintento=lambda p,f:'invalid'
        self.finish(run);self.assertEqual(fn.call_count,1);self.assertTrue(run.fallidos)

if __name__=='__main__':unittest.main()
