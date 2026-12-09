"""Mejoras 11-15 de la auditoría (3-12-2026), solo interfaz y sin teléfonos:
11 «En curso» en la cabecera con su Detener · 12 «lanzada por …» en Scripts · 13 nombres legibles y secciones
· 14 a cuántos teléfonos va cada botón · 15 Registro visible, con filtro y errores sin leer.
Los métodos de la ventana (app.App) se prueban de verdad, con widgets reales y el resto simulado.
python -B -m unittest discover -s tests -p test_interfaz.py -v"""
import queue
import tempfile
import threading
import tkinter as tk
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk
from types import MethodType, SimpleNamespace
from unittest.mock import Mock, patch

import app
from core import config, indicadores, motor, registro, theme
from core.ui_scripts import ScriptsTab, etiqueta, grupos_de_parametros

RAIZ = Path(__file__).resolve().parents[1]


def ejecucion(nombre="Ronda Instagram", ciclo=1, ciclos=2, completados=None, serials=("a", "b"), secuencia=False):
    return SimpleNamespace(script=SimpleNamespace(nombre=nombre), ciclo=ciclo, ciclos=ciclos, serials=list(serials),
                           completados=completados or {s: 0 for s in serials}, es_secuencia=secuencia,
                           stop=threading.Event(), activa=True)


# --- Textos sin widgets --------------------------------------------------------------------------------------

class IndicadoresTests(unittest.TestCase):
    def test_destino_de_los_botones(self):
        self.assertEqual(indicadores.destino(0, 39), "todos (39)")
        self.assertEqual(indicadores.destino(1, 39), "1 seleccionado")
        self.assertEqual(indicadores.destino(3, 39), "3 seleccionados")
        self.assertEqual(indicadores.destino(0, 0), "ningún teléfono")
        self.assertIn("todos los conectados (39)", indicadores.pista_destino(0, 39))
        self.assertIn("2 teléfonos seleccionados", indicadores.pista_destino(2, 39))

    def test_avance_igual_que_la_barra_de_scripts(self):
        run = ejecucion(ciclo=2, ciclos=4, completados={"a": 2, "b": 1}, secuencia=True)
        barra = min(100, sum(run.completados.values()) / (run.ciclos * len(run.serials)) * 100)  # ScriptsTab.phone_row
        self.assertEqual(indicadores.avance(run), f"Etapa 2/4 · {int(barra)} %")
        self.assertEqual(indicadores.avance(ejecucion(ciclo=0, ciclos=0)), "Ciclo 1/∞")

    def test_en_curso(self):
        ahora = datetime(2026, 12, 3, 12, 0, 0)
        principal, claude, parar = indicadores.en_curso()
        self.assertEqual((principal, claude, parar), ("Nada en curso", "", False))
        run = ejecucion("Ronda completa", ciclo=2, ciclos=4, secuencia=True)
        principal, claude, parar = indicadores.en_curso(run, "Claude", macros=1, tareas=["Mañana"],
                                                        claude=(ahora - timedelta(seconds=75), "tocar serie=a x=1"),
                                                        ahora=ahora)
        self.assertEqual(principal, "▶  Ronda completa · Etapa 2/4 · 0 % · por Claude  ·  1 macro en curso  ·  Tarea «Mañana»")
        self.assertEqual(claude, "Última orden de Claude, hace 1 min: tocar serie=a x=1")
        self.assertTrue(parar)
        run.stop.set()
        self.assertIn("deteniendo…", indicadores.en_curso(run)[0])
        principal, _, parar = indicadores.en_curso(validando=True)
        self.assertEqual((principal, parar), ("▶  Validando teléfonos…", False))  # validar no tiene Detener
        self.assertEqual(indicadores.en_curso(tareas=["a", "b"])[0], "▶  2 tareas programadas en curso")
        self.assertLessEqual(len(indicadores.en_curso(ejecucion("x" * 300))[0]), 120)

    def test_aviso_de_scripts(self):
        inicio, fin = datetime(2026, 12, 3, 12, 3), datetime(2026, 12, 3, 12, 40)
        # La elegida arriba es la que corre: una línea, sin repetir el nombre.
        self.assertEqual(indicadores.aviso_scripts("Ronda completa", "Claude", inicio, True),
                         "▶ En curso · lanzada por Claude a las 12:03")
        # Arriba hay otra (el caso del 3-12 con «Etapa dos»): se dice cuál corre.
        self.assertEqual(indicadores.aviso_scripts("Ronda completa", "Claude", inicio, True, otra_elegida=True),
                         "▶ En curso: «Ronda completa» · lanzada por Claude a las 12:03 (arriba está elegida otra)")
        self.assertEqual(indicadores.aviso_scripts("X", "ti", inicio, False, fin),
                         "Última ejecución · lanzada por ti · 12:03–12:40")
        self.assertEqual(indicadores.aviso_scripts("X", "el horario «Mañana»", inicio, False, fin, otra_elegida=True),
                         "Última ejecución: «X» · lanzada por el horario «Mañana» · 12:03–12:40")


class RegistroTests(unittest.TestCase):
    def test_que_es_un_error(self):
        errores = ["Error: tiempo agotado", "Error interno al procesar el evento 'log' (detalles en logs\\errores.log)",
                   "[Equipo 1] error: NoEncontrado: botón", "Macro x: error: no hay teléfonos",
                   "No llegó una orden a Equipo 1: adb", "adb devices falló: timeout", "No se pudo guardar el zoom",
                   "Aviso: el servidor adb no responde", "La rutina por etapas se cortó: ValueError: x"]
        normales = ["Script «Ronda» en 3 teléfono(s).", "Ronda completa: con errores · 2 de 4 etapas hechas · 30 s",
                    "Reintento automático 1/2 en 3 teléfono(s) fallidos", "Instalando app.apk en 3 teléfono(s)…",
                    "[Equipo 1] me gusta puesto", "Validación: 2 de 3 teléfonos listos."]
        for texto in errores:
            with self.subTest(texto=texto):
                self.assertTrue(registro.es_error(texto))
        for texto in normales:
            with self.subTest(texto=texto):
                self.assertFalse(registro.es_error(texto))

    def test_filtros_y_sin_leer(self):
        r = registro.Registro(maximo=5)
        r.anotar("10:00:00", "Abriendo")
        r.anotar("10:00:01", "[Equipo 1] error: x", registro.SCRIPT)
        r.anotar("10:00:02", "Claude: escribir texto=error: prueba", registro.CLAUDE)  # una orden nunca es error
        self.assertEqual(r.sin_leer, 1)
        self.assertEqual([l["texto"] for l in r.ver("Errores")], ["[Equipo 1] error: x"])
        self.assertEqual(len(r.ver("Claude")), 1)
        self.assertEqual(len(r.ver("Scripts")), 1)
        self.assertEqual(len(r.ver("Todo")), 3)
        r.leidos()
        self.assertEqual(r.sin_leer, 0)
        for i in range(10):
            r.anotar("10:01:00", f"línea {i}")
        self.assertEqual(len(r.ver("Todo")), 5)  # como mucho «maximo» líneas


class ParametrosTests(unittest.TestCase):
    def script(self, parametros, etiquetas=None, secciones=None):
        return SimpleNamespace(parametros=parametros, etiquetas=etiquetas or {}, secciones=secciones or [])

    def test_etiqueta(self):
        s = self.script({"reels_por_cuenta": 1}, {"cuentas": "Cuentas a recorrer"})
        self.assertEqual(etiqueta(s, "cuentas"), "Cuentas a recorrer")
        self.assertEqual(etiqueta(s, "reels_por_cuenta"), "Reels por cuenta")
        self.assertEqual(etiqueta(None, "repost_en_feed"), "Repost en feed")

    def test_grupos(self):
        s = self.script({"a": 1, "b": 2, "c": 3, "d": 4}, secciones=[("Uno", ["b", "zz"]), ("Vacía", ["zz"]),
                                                                       ("Dos", ["a", "b"])])
        self.assertEqual(grupos_de_parametros(s), [("Uno", ["b"]), ("Dos", ["a"]), ("Otras opciones", ["c", "d"])])
        self.assertEqual(grupos_de_parametros(self.script({"a": 1, "b": 2})), [("", ["a", "b"])])

    def test_los_scripts_de_la_granja_tienen_todo_rotulado(self):
        for archivo, script in motor.listar(str(RAIZ / "scripts")):
            with self.subTest(archivo=archivo):
                self.assertNotIsInstance(script, str)
                if script.secciones:
                    sueltas = [k for t, claves in grupos_de_parametros(script) if t == "Otras opciones" for k in claves]
                    self.assertEqual(sueltas, [], "toda clave tiene su sección")
                    self.assertEqual(set(script.parametros) - set(script.etiquetas), set(), "toda clave tiene nombre")

    def test_etiquetas_mal_escritas_no_impiden_cargar_el_script(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "roto.py"
            ruta.write_text("PARAMETROS = {'a': 1}\nETIQUETAS = 5\nSECCIONES = [('x', 7)]\n"
                            "def ejecutar(tel, p):\n    return []\n", encoding="utf-8")
            script = motor.Script(str(ruta))
            self.assertEqual((script.etiquetas, script.secciones, script.parametros), ({}, [], {"a": 1}))


# --- Pestaña Scripts real ---------------------------------------------------------------------------------------

class Ctrl:
    def ready(self):
        return ["a"]

    def label(self, s):
        return "Equipo " + s
    display_name = label


class ScriptsTabTests(unittest.TestCase):
    def setUp(self):
        base = RAIZ / ".preparacion-pruebas" / "tests"
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        tmp = Path(self.temp.name)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        theme.apply(self.root)
        cfg = config.load()
        cfg.update(scripts_dir=str(RAIZ / "scripts"), script_settings_file=str(tmp / "settings.json"),
                   script_history_dir=str(tmp / "historial"), script_captura_error=False)
        self.app = SimpleNamespace(root=self.root, nb=ttk.Notebook(self.root), cfg=cfg, ctrl=Ctrl(), scroll_tabs=[],
                                   log=Mock(), closing=False, events=queue.Queue(), targets=lambda: ["a"])
        # Ningún aviso en pantalla durante las pruebas: si la pestaña quisiera mostrar uno, la prueba falla.
        aviso = patch("core.ui_scripts.messagebox", **{f"{n}.side_effect": AssertionError(f"messagebox.{n}")
                                                        for n in ("showerror", "showinfo", "askyesno")})
        aviso.start()
        self.addCleanup(aviso.stop)
        self.panel = ScriptsTab(self.app)
        p = patch.object(motor.Ejecucion, "start", autospec=True)
        p.start()
        self.addCleanup(p.stop)

    def elegir(self, nombre):
        self.panel.combo.set(nombre)
        self.panel.show_script(False)
        return self.panel.current_script()

    def textos(self, estilo=None):
        return [w.cget("text") for w in self.panel.params_frame.winfo_children()
                if isinstance(w, ttk.Label) and (estilo is None or w.cget("style") == estilo)]

    def test_secciones_y_nombres_legibles(self):
        self.elegir("Ronda Instagram")
        self.assertEqual(self.textos("Kicker.TLabel"), ["QUÉ CUENTAS", "QUÉ HACER", "REELS", "FEED", "RITMO"])
        self.assertIn("Cuentas a recorrer:", self.textos())
        self.assertNotIn("reels por cuenta:", self.textos())

    def test_mismos_valores_y_mismo_orden_que_antes(self):
        for nombre in self.panel.scripts:
            with self.subTest(rutina=nombre):
                script = self.elegir(nombre)
                params = self.panel.read_params()
                self.assertEqual(list(params), list(script.parametros))
                self.assertEqual(params, {k: motor.convertir(v if not isinstance(v, (list, tuple)) else "\n".join(map(str, v)), v)
                                          for k, v in script.parametros.items()})

    def test_guardar_configuracion_guarda_las_mismas_claves(self):
        script = self.elegir("Ronda Instagram")
        self.panel.save_current()
        guardado = self.panel.store.preset(script.archivo)["params"]
        self.assertEqual(list(guardado), list(script.parametros))

    def test_error_con_el_nombre_legible(self):
        self.elegir("Ronda Instagram")
        widget, _ = self.panel.campos["reels_por_cuenta"]
        widget.delete(0, "end")
        widget.insert(0, "muchos")
        with self.assertRaisesRegex(ValueError, "«Reels por cuenta»"):
            self.panel.read_params()

    def test_aviso_lanzada_por_claude_y_al_terminar(self):
        script = self.elegir("Ronda Instagram")
        self.elegir("Ronda Facebook")  # el selector muestra otra rutina, como pasó el 3-12 con «Etapa dos»
        self.assertFalse(self.panel.running_note.winfo_manager())
        self.panel.launch(script, ["a"], dict(script.parametros), {"cycles": 1}, origen=indicadores.POR_CLAUDE)
        nota = self.panel.running_note
        self.assertTrue(nota.winfo_manager())
        self.assertTrue(nota.cget("text").startswith("▶ En curso: «Ronda Instagram» · lanzada por Claude a las "))
        self.assertTrue(nota.cget("text").endswith("(arriba está elegida otra)"))
        self.assertEqual(nota.cget("style"), "Running.TLabel")
        self.assertFalse(self.panel.desc.winfo_manager())  # mientras corre, el aviso ocupa el sitio de la descripción
        self.panel.on_event("fin", "Ronda Instagram: terminado")
        self.assertTrue(nota.cget("text").startswith("Última ejecución: «Ronda Instagram» · lanzada por Claude · "))
        self.assertEqual(nota.cget("style"), "Hint.TLabel")
        self.assertTrue(self.panel.desc.winfo_manager())
        hijos = self.panel.desc.master.pack_slaves()
        self.assertLess(hijos.index(self.panel.desc), hijos.index(nota))  # la descripción vuelve encima del aviso
        self.elegir("Ronda Instagram")  # al elegir la misma, el aviso ya no repite el nombre
        self.assertTrue(nota.cget("text").startswith("Última ejecución · lanzada por Claude · "))

    def test_lanzada_por_ti_y_por_un_horario(self):
        script = self.elegir("Ronda Instagram")
        self.panel.launch(script, ["a"], dict(script.parametros), {"cycles": 1})
        self.assertRegex(self.panel.running_note.cget("text"), r"^▶ En curso · lanzada por ti a las \d\d:\d\d$")
        self.panel.on_event("fin", "ok")
        tarea = self.panel.store.put_task({"nombre": "Mañana", "script": script.archivo, "params": dict(script.parametros),
                                           "options": {"cycles": 1}, "hora": "09:00", "dias": [], "series": [],
                                           "activa": True})
        self.panel.run_schedule(tarea)
        self.assertIn("lanzada por el horario «Mañana»", self.panel.running_note.cget("text"))

    def test_lo_que_registra_un_script_va_al_filtro_scripts(self):
        self.panel.on_event("log", "[Equipo a] me gusta puesto")
        self.app.log.assert_called_with("[Equipo a] me gusta puesto", origen="script")


# --- Métodos reales de la ventana (app.App) sobre widgets reales ------------------------------------------------

def enlazar(falso, *nombres):
    for nombre in nombres:
        setattr(falso, nombre, MethodType(getattr(app.App, nombre), falso))
    falso.log_tags = app.App.log_tags
    return falso


class VentanaCase(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        theme.apply(self.root)


class RegistroVentanaTests(VentanaCase):
    def setUp(self):
        super().setUp()
        cabeza = ttk.Frame(self.root)
        cabeza.pack()
        cuerpo = ttk.Frame(self.root)
        cuerpo.pack()
        filtro = ttk.Combobox(cabeza, values=registro.FILTROS, state="readonly")
        filtro.set("Todo")
        self.v = enlazar(SimpleNamespace(registro=registro.Registro(), log_filter=filtro, activity_body=cuerpo,
                                         log_text=tk.Text(cuerpo), unread_button=ttk.Button(cabeza),
                                         activity_toggle=ttk.Button(cabeza)),
                         "log", "append", "render_log", "show_unread", "show_errors", "toggle_activity", "remember")
        self.v.log_text.pack()
        guardar = patch.object(app.config, "save")  # nunca el config.json de verdad
        self.guardado = guardar.start()
        self.addCleanup(guardar.stop)

    def lineas(self):
        return [l for l in self.v.log_text.get("1.0", "end").splitlines() if l]

    def test_filtro_y_errores_sin_leer(self):
        self.v.log("Abriendo la ventana")
        self.v.log("Error: tiempo agotado")
        self.v.log("Claude: tocar serie=a", origen=registro.CLAUDE)
        self.v.log("[Equipo a] me gusta puesto", origen=registro.SCRIPT)
        self.assertEqual(len(self.lineas()), 4)
        self.assertTrue(self.v.unread_button.winfo_manager())
        self.assertEqual(self.v.unread_button.cget("text"), "⚠ 1 error sin leer")
        self.assertIn("error", self.v.log_text.tag_names("2.0"))
        self.v.log_filter.set("Claude")
        self.v.render_log()
        self.assertEqual([l[10:] for l in self.lineas()], ["Claude: tocar serie=a"])
        self.assertTrue(self.v.unread_button.winfo_manager())  # mirar Claude no cuenta como leer errores
        self.v.show_errors()
        self.assertEqual(self.v.log_filter.get(), "Errores")
        self.assertEqual([l[10:] for l in self.lineas()], ["Error: tiempo agotado"])
        self.assertFalse(self.v.unread_button.winfo_manager())
        self.v.log("No se pudo guardar el zoom")  # llega mientras se miran los errores: ya está leído
        self.assertEqual(self.v.registro.sin_leer, 0)
        self.v.log("Otra cosa")  # no pasa el filtro: no se ve, pero se guarda
        self.assertEqual(len(self.lineas()), 2)
        self.assertEqual(len(self.v.registro.ver("Todo")), 6)

    def test_ocultar_y_mostrar(self):
        self.v.toggle_activity()
        self.assertFalse(self.v.activity_body.winfo_manager())
        self.assertEqual(self.v.activity_toggle.cget("text"), "Mostrar")
        self.guardado.assert_called_with({"registro_visible": False})  # se recuerda al abrir otra vez
        self.v.log("Error: algo")
        self.v.show_errors()  # el aviso lleva a los errores aunque el Registro esté plegado
        self.assertTrue(self.v.activity_body.winfo_manager())
        self.assertEqual(self.v.registro.sin_leer, 0)
        self.guardado.assert_called_with({"registro_visible": True})


class BotonesTests(VentanaCase):
    def test_cada_boton_dice_a_cuantos_va(self):
        seleccion = []
        dispositivos = {s: SimpleNamespace(transport="usb" if s != "c" else "wifi") for s in "abc"}
        v = enlazar(SimpleNamespace(ctrl=SimpleNamespace(ready=lambda: list("abc"), devices=dispositivos),
                                    selected=lambda: list(seleccion), target_buttons=[],
                                    target_hint=ttk.Label(self.root), console_button=ttk.Button(self.root)),
                    "watch_target", "update_target_labels")
        botones = {texto: ttk.Button(self.root, text=texto) for texto in
                   ("Ver pantallas", "Activar ADB por Wi-Fi", "Desconectar Wi-Fi", "Instalar APK en los seleccionados…",
                    "▶ Ejecutar", "▶ Reproducir en seleccionados", "Seleccionar todos")}
        for texto, boton in botones.items():
            v.watch_target(boton, texto)
        self.assertEqual(len(v.target_buttons), 6)  # «Seleccionar todos» no va a ningún teléfono
        v.update_target_labels()
        texto = {t: b.cget("text") for t, b in botones.items()}
        self.assertEqual(texto["Ver pantallas"], "Ver pantallas (3)")
        self.assertEqual(texto["Instalar APK en los seleccionados…"], "Instalar APK en todos (3)…")
        self.assertEqual(texto["▶ Ejecutar"], "▶ Ejecutar en todos (3)")
        self.assertEqual(texto["Activar ADB por Wi-Fi"], "Activar ADB por Wi-Fi (0)")
        self.assertEqual(texto["Seleccionar todos"], "Seleccionar todos")
        self.assertEqual(v.console_button.cget("text"), "Ejecutar sin -s")
        seleccion[:] = ["a", "c"]
        v.update_target_labels()
        self.assertEqual(botones["▶ Reproducir en seleccionados"].cget("text"), "▶ Reproducir en 2 seleccionados")
        self.assertEqual(botones["Activar ADB por Wi-Fi"].cget("text"), "Activar ADB por Wi-Fi (1)")
        self.assertEqual(botones["Desconectar Wi-Fi"].cget("text"), "Desconectar Wi-Fi (1)")
        self.assertEqual(v.console_button.cget("text"), "Ejecutar en 2")
        self.assertIn("2 teléfonos seleccionados", v.target_hint.cget("text"))


class EnCursoVentanaTests(VentanaCase):
    def setUp(self):
        super().setUp()
        self.paradas = []
        self.scheduler = SimpleNamespace(running={})
        self.player = SimpleNamespace(running=lambda: self.macros)
        self.macros = 0
        self.tab = SimpleNamespace(run=None, origen="Claude", _checking=False,
                                   stop=lambda: self.paradas.append("rutina"))
        self.v = enlazar(SimpleNamespace(scripts_tab=self.tab, scheduler=self.scheduler, player=self.player,
                                         task_store=SimpleNamespace(get=lambda i: {"nombre": "Mañana", "macro": "m"}),
                                         ultima_claude=None, en_curso_label=ttk.Label(self.root),
                                         claude_state_label=ttk.Label(self.root),
                                         stop_all_button=ttk.Button(self.root),
                                         stop_playback=lambda: self.paradas.append("macros y tareas")),
                         "refresh_en_curso", "stop_everything")

    def test_nada_en_curso(self):
        self.v.refresh_en_curso()
        self.assertEqual(self.v.en_curso_label.cget("text"), "Nada en curso")
        self.assertTrue(self.v.stop_all_button.instate(["disabled"]))
        self.v.stop_everything()
        self.assertEqual(self.paradas, [])

    def test_rutina_macro_tarea_y_claude(self):
        self.tab.run = ejecucion("Ronda completa", ciclo=1, ciclos=4, secuencia=True)
        self.macros = 1
        self.scheduler.running["t1"] = threading.Event()
        self.v.ultima_claude = (datetime.now(), "ronda_completa perfil=santiago")
        self.v.refresh_en_curso()
        texto = self.v.en_curso_label.cget("text")
        self.assertIn("Ronda completa · Etapa 1/4", texto)
        self.assertIn("por Claude", texto)
        self.assertIn("1 macro en curso", texto)
        self.assertIn("Tarea «Mañana»", texto)
        self.assertEqual(self.v.en_curso_label.cget("style"), "StateBusy.TLabel")
        self.assertIn("ronda_completa perfil=santiago", self.v.claude_state_label.cget("text"))
        self.assertTrue(self.v.stop_all_button.instate(["!disabled"]))
        self.v.stop_everything()  # las mismas paradas que los Detener de Scripts y de Macros
        self.assertEqual(self.paradas, ["rutina", "macros y tareas"])

    def test_una_rutina_terminada_no_cuenta(self):
        self.tab.run = ejecucion()
        self.tab.run.activa = False
        self.v.refresh_en_curso()
        self.assertEqual(self.v.en_curso_label.cget("text"), "Nada en curso")


if __name__ == "__main__":
    unittest.main()
