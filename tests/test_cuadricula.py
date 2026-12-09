"""La cuadrícula de pantallas real de la ventana (app.ScreenGrid) con pantallas simuladas (3-12-2026):
el cuadro ya reducido por el hilo de cada pantalla, el tamaño real leído en segundo plano y los toques sin adb.
python -B -m unittest discover -s tests -p test_cuadricula.py -v"""
import threading
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import app
from core import stream


class Pantallas:
    def __init__(self):
        self.streams, self.lock = {}, threading.RLock()

    def snapshot(self):
        return dict(self.streams)


class AdbFalso:
    def __init__(self):
        self.sizes, self.llamadas = {}, []

    def cached_screen_size(self, serial):
        return self.sizes.get(serial)

    def screen_size(self, serial):
        self.llamadas.append(serial)
        return (720, 1600)


class CuadriculaTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.pedidos = []
        self.adb = AdbFalso()
        self.pantallas = Pantallas()
        self.ctrl = SimpleNamespace(streams=self.pantallas, adb=self.adb, last_size={}, display_name=lambda s: s)
        self.app = SimpleNamespace(on_pc_key=lambda e: None, show_active=lambda e=None: None, closing=True,
                                   zoom_var=tk.BooleanVar(master=self.root, value=False),
                                   tree=SimpleNamespace(selection=lambda: ()), sync_zoom_quality=lambda f: None,
                                   ctrl=self.ctrl, active="", report_error=lambda w, e: None,
                                   pool=SimpleNamespace(submit=lambda fn: self.pedidos.append(fn)))
        self.grid = app.ScreenGrid(self.root, self.app)
        self.grid.build_pager(self.root)  # como hace la ventana al construirse
        self.grid.size = (900, 700)
        self.cuadro = Image.new("RGB", (480, 1067), (30, 120, 200))
        for serie in ("a", "b"):
            self.pantallas.streams[serie] = SimpleNamespace(frame=None, frame_id=0, reducido=None, objetivo="viejo",
                                                            status="")
        self.grid.set_serials(["a", "b"])

    def test_al_rehacer_la_distribucion_se_pide_el_tamano_de_las_que_se_ven(self):
        self.assertTrue(all(p.objetivo is None for p in self.pantallas.streams.values()))
        self.grid.draw_all()
        for serie, tile in self.grid.tiles.items():
            self.assertEqual(self.pantallas.streams[serie].objetivo, tile["cell"][2:])

    def test_usa_el_cuadro_ya_reducido_sin_reescalar_en_la_interfaz(self):
        self.grid.draw_all()
        p = self.pantallas.streams["a"]
        p.frame, p.frame_id = self.cuadro, 1
        p.reducido = (1, stream.reducir(self.cuadro, p.objetivo))
        with patch.object(Image.Image, "resize", side_effect=AssertionError("no debe reescalar en la interfaz")):
            self.grid.draw_all()
        tile = self.grid.tiles["a"]
        self.assertEqual(tile["shown"], 1)
        self.assertEqual(tile["rect"][2:], p.reducido[1].size)

    def test_si_el_reducido_no_es_de_este_cuadro_reescala_como_antes(self):
        self.grid.draw_all()
        p = self.pantallas.streams["a"]
        p.frame, p.frame_id = self.cuadro, 2
        p.reducido = (1, Image.new("RGB", (10, 10)))  # de otro cuadro y de otro tamaño
        self.grid.draw_all()
        tile = self.grid.tiles["a"]
        self.assertEqual(tile["rect"][2:], stream.encajar(480, 1067, tile["cell"][2:]))

    def test_tamano_real_en_segundo_plano_como_mucho_cada_10_s(self):
        self.grid.draw_all()
        self.grid.draw_all()
        self.assertEqual(len(self.pedidos), 2)  # uno por teléfono, no uno por dibujo
        self.pedidos[0]()
        self.assertEqual(self.adb.llamadas, ["a"])
        self.adb.sizes["a"] = self.adb.sizes["b"] = (1080, 2400)
        self.grid.size_requests.clear()
        self.grid.draw_all()
        self.assertEqual(len(self.pedidos), 2)  # ya guardado: no se pide

    def test_un_toque_no_llama_a_adb_si_hay_un_tamano_conocido(self):
        p = self.pantallas.streams["a"]
        p.frame, p.frame_id = self.cuadro, 1
        self.grid.draw_all()
        ix, iy, w, h = self.grid.tiles["a"]["rect"]
        self.ctrl.last_size["a"] = (1080, 2400)
        x, y = self.grid.to_device("a", ix + w / 2, iy + h / 2)
        self.assertEqual(self.adb.llamadas, [])
        self.assertAlmostEqual(x, 1079 / 2, delta=3)
        self.ctrl.last_size.clear()
        self.grid.to_device("a", ix, iy)  # sin ningún tamaño conocido: como antes, se pregunta a adb
        self.assertEqual(self.adb.llamadas, ["a"])


if __name__ == "__main__":
    unittest.main()
