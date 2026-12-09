"""Mejoras 1-8 de la auditoría (3-12-2026), sin teléfonos ni ventana:
cerrojo de las pantallas, cola de eventos por tramos, reescalado fuera de la interfaz, config.json dañado,
tamaño de pantalla sin adb y catálogo de herramientas de Claude igual en todas partes.
python -B -m unittest discover -s tests -p test_auditoria.py -v"""
import ast
import collections
import inspect
import json
import queue
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from core import assistant, config, eventos, stream
from core.adb import Adb
from core.bridge import ClaudeBridge

RAIZ = Path(__file__).resolve().parents[1]
MCP_PROYECTO = RAIZ / "mcp_server.py"
MCP_GLOBAL = Path.home() / "Downloads" / "controlbot" / "mcp_server.py"


# --- 1. Pantallas en vivo con cerrojo --------------------------------------------------------------------------

class Pantalla:
    """ScreenStream de mentira: no abre adb ni hilos."""
    creadas = []

    def __init__(self, manager, serial, quality):
        self.serial, self.quality, self.running, self.local_port, self.level = serial, quality, True, None, None
        self.objetivo = self.reducido = None
        time.sleep(0.0005)  # da tiempo a que otro hilo se cuele, como al arrancar una de verdad
        Pantalla.creadas.append(self)

    def stop(self):
        self.running = False

    def restart(self):
        pass


def gestor():
    m = object.__new__(stream.StreamManager)
    m.streams, m.lock, m.server, m.problem, m.cfg = {}, threading.RLock(), "scrcpy-server", "", {"hd_small_grid": False}
    return m


class PantallasTests(unittest.TestCase):
    def setUp(self):
        Pantalla.creadas = []
        p = patch.object(stream, "ScreenStream", Pantalla)
        p.start()
        self.addCleanup(p.stop)

    def test_arranques_y_paradas_a_la_vez_no_dejan_pantallas_de_mas(self):
        m = gestor()

        def golpear(semilla):
            azar = random.Random(semilla)
            for _ in range(150):
                accion = azar.random()
                if accion < .45:
                    m.start("a")
                elif accion < .65:
                    m.start("a", "focus")
                else:
                    m.stop("a")
        hilos = [threading.Thread(target=golpear, args=(i,)) for i in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        m.start("a")
        encendidas = [p for p in Pantalla.creadas if p.running]
        self.assertEqual(len(encendidas), 1, "solo puede quedar encendida la pantalla que está en la lista")
        self.assertIs(encendidas[0], m.streams["a"])

    def test_snapshot_es_una_copia(self):
        m = gestor()
        m.start("a")
        copia = m.snapshot()
        copia.pop("a")
        self.assertIn("a", m.streams)
        m.stop_all()
        self.assertEqual(m.streams, {})
        self.assertFalse(any(p.running for p in Pantalla.creadas))


# --- 2. Cola de eventos por tramos ----------------------------------------------------------------------------

def progreso(serie, paso):
    return ("script", "progreso", {"serie": serie, "paso": paso})


class EventosTests(unittest.TestCase):
    def test_agrupar_deja_el_ultimo_de_cada_telefono_y_el_orden(self):
        lista = [("log", "uno"), progreso("a", 1), progreso("b", 1), ("devices", ["x"]), progreso("a", 2),
                 ("script", "estado", ("a", "corriendo")), ("devices", ["x", "y"]), ("script", "estado", ("a", "terminado")),
                 ("script", "fin", "resumen"), ("done", None, None, None, None)]
        self.assertEqual(eventos.agrupar(lista),
                         [("log", "uno"), progreso("b", 1), progreso("a", 2), ("devices", ["x", "y"]),
                          ("script", "estado", ("a", "terminado")), ("script", "fin", "resumen"),
                          ("done", None, None, None, None)])

    def test_nada_que_agrupar_queda_igual(self):
        lista = [("log", "a"), ("log", "a"), ("script", "fila", {"x": 1}), ("script", "fila", {"x": 1}), ("claude", "t")]
        self.assertEqual(eventos.agrupar(lista), lista)

    def test_atender_por_tramos_sin_perder_ni_desordenar(self):
        cola, pendientes, hechos = queue.Queue(), collections.deque(), []
        for i in range(10):
            cola.put(("log", i))
        tiempo = [0.0]

        def manejar(evento):
            hechos.append(evento[1])
            tiempo[0] += .02  # cada evento «cuesta» 20 ms
        quedan = eventos.atender(pendientes, cola, manejar, lambda e, x: None, presupuesto=.05, reloj=lambda: tiempo[0])
        self.assertTrue(quedan)
        self.assertEqual(hechos, [0, 1, 2])
        cola.put(("log", 10))
        while eventos.atender(pendientes, cola, manejar, lambda e, x: None, presupuesto=.05, reloj=lambda: tiempo[0]):
            pass
        self.assertEqual(hechos, list(range(11)))

    def test_un_evento_que_falla_no_para_los_demas(self):
        cola, fallos, hechos = queue.Queue(), [], []
        for i in range(3):
            cola.put(("log", i))

        def manejar(evento):
            if evento[1] == 1:
                raise ValueError("roto")
            hechos.append(evento[1])
        self.assertFalse(eventos.atender(collections.deque(), cola, manejar, lambda e, x: fallos.append((e, str(x)))))
        self.assertEqual(hechos, [0, 2])
        self.assertEqual(fallos, [(("log", 1), "roto")])


# --- 3. Reescalado en el hilo de cada pantalla ---------------------------------------------------------------

class ReescaladoTests(unittest.TestCase):
    def test_mismo_tamano_y_mismos_pixeles_que_la_ventana_antes(self):
        azar = random.Random(3)
        imagen = Image.new("RGB", (480, 1067))
        imagen.putdata([(azar.randrange(256), azar.randrange(256), azar.randrange(256)) for _ in range(480 * 1067)])
        for celda in ((212.5, 451.0), (97.33, 140.0), (600.0, 300.0), (1.0, 1.0), (-4.0, 10.0)):
            with self.subTest(celda=celda):
                cw, ch = celda
                k = min(cw / imagen.width, ch / imagen.height)  # el cálculo que hacía draw_frame
                antes = (max(1, int(imagen.width * k)), max(1, int(imagen.height * k)))
                self.assertEqual(stream.encajar(imagen.width, imagen.height, celda), antes)
                self.assertEqual(stream.reducir(imagen, celda).tobytes(),
                                 imagen.resize(antes, Image.BILINEAR).tobytes())


# --- 4. config.json dañado --------------------------------------------------------------------------------------

class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.ruta = Path(self.dir.name) / "config.json"
        p = patch.object(config, "CONFIG_FILE", str(self.ruta))
        p.start()
        self.addCleanup(p.stop)

    def copias(self):
        return list(Path(self.dir.name).glob("config.json.dañado-*"))

    def test_json_roto_se_aparta_y_se_arranca_con_los_iniciales(self):
        self.ruta.write_text('{"auto_zoom": false,', encoding="utf-8")
        cfg = config.load()
        self.assertEqual(cfg, config.DEFAULTS)
        self.assertIn("copia en", config.PROBLEMA)
        self.assertFalse(self.ruta.exists())
        [copia] = self.copias()
        self.assertEqual(copia.read_text(encoding="utf-8"), '{"auto_zoom": false,')
        config.save({"auto_zoom": False})  # guardar sigue funcionando, sobre un archivo nuevo
        self.assertEqual(json.loads(self.ruta.read_text(encoding="utf-8")), {"auto_zoom": False})

    def test_json_que_no_es_un_objeto(self):
        self.ruta.write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(config.load(), config.DEFAULTS)
        self.assertIn("objeto de ajustes", config.PROBLEMA)
        self.assertEqual(len(self.copias()), 1)

    def test_bueno_o_ausente_igual_que_antes(self):
        self.assertEqual(config.load(), config.DEFAULTS)
        self.assertEqual(config.PROBLEMA, "")
        self.ruta.write_text('{"auto_zoom": false, "otro": 1}', encoding="utf-8")
        cfg = config.load()
        self.assertEqual((cfg["auto_zoom"], cfg["otro"], config.PROBLEMA), (False, 1, ""))
        self.assertEqual(self.copias(), [])


# --- 5. Tamaño de pantalla sin adb en la interfaz -------------------------------------------------------------

class TamanoTests(unittest.TestCase):
    def test_cached_screen_size_nunca_llama_a_adb(self):
        adb = Adb("adb")
        with patch.object(adb, "_exec", side_effect=AssertionError("no debe llamar a adb")):
            self.assertIsNone(adb.cached_screen_size("a"))
            adb._sizes["a"] = (1080, 2400)
            self.assertEqual(adb.cached_screen_size("a"), (1080, 2400))


# --- 8. Catálogo de herramientas de Claude --------------------------------------------------------------------
# Desde la auditoría 9 hay un solo catálogo (core/herramientas.py): sus pruebas están en tests/test_herramientas.py.


if __name__ == "__main__":
    unittest.main()
