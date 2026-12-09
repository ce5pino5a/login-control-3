"""Auditoría 9, 19-21 y 24 (3-12-2026): catálogo único de herramientas de Claude, permisos y teléfonos ocupados.

El contrato de abajo (CONTRATO) son las 22 herramientas de siempre con sus parámetros y valores por defecto: si
cambia, cambia lo que recibe Claude, y eso solo se hace con aprobación expresa.
"""
import asyncio
import importlib.util
import inspect
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core import assistant, herramientas, ocupacion  # noqa: E402
from core.bridge import ClaudeBridge  # noqa: E402
from core.controller import Delivery, esperar_entregas  # noqa: E402

MCP_PROYECTO = RAIZ / "mcp_server.py"
MCP_GLOBAL = Path.home() / "Downloads" / "controlbot" / "mcp_server.py"

# nombre: (herramienta del puente, [(parámetro, defecto o None si es obligatorio)], respuesta)
CONTRATO = {
    "listar_telefonos": ("dispositivos", [], "texto"),
    "captura_pantalla": ("captura", [("serie", None)], "imagen"),
    "elementos_pantalla": ("elementos", [("serie", None)], "texto"),
    "tocar": ("tocar", [("series", None), ("x", None), ("y", None)], "directa"),
    "deslizar": ("deslizar", [("series", None), ("x1", None), ("y1", None), ("x2", None), ("y2", None), ("ms", 300)],
                 "directa"),
    "pulsacion_larga": ("mantener", [("series", None), ("x", None), ("y", None), ("ms", 800)], "directa"),
    "tecla": ("tecla", [("series", None), ("tecla", None)], "directa"),
    "escribir_texto": ("escribir", [("series", None), ("texto", None)], "texto"),
    "abrir_app": ("abrir_app", [("series", None), ("paquete", None)], "texto"),
    "listar_apps": ("apps", [("serie", None), ("filtro", "")], "texto"),
    "espejar_pantallas": ("espejar", [("series", None)], "directa"),
    "comando_shell": ("shell", [("series", None), ("comando", None)], "texto"),
    "instalar_apk": ("instalar_apk", [("series", None), ("ruta", None)], "texto"),
    "enviar_archivo": ("enviar_archivo", [("series", None), ("ruta", None), ("destino", "/sdcard/Download/")], "texto"),
    "ronda_completa": ("ronda_completa", [("perfil", None), ("instagram", ""), ("facebook", ""), ("etapas", ""),
                                          ("numero_post", 0), ("series", None)], "texto"),
    "estado_ronda": ("estado_ronda", [], "texto"),
    "detener_ronda": ("detener_ronda", [], "texto"),
    "programar_ronda": ("programar_ronda", [("perfil", None), ("hora", None), ("dias", "todos"), ("instagram", ""),
                                            ("facebook", ""), ("etapas", ""), ("numero_post", 0), ("nombre", "")],
                        "texto"),
    "rondas_programadas": ("rondas_programadas", [], "texto"),
    "borrar_ronda_programada": ("borrar_ronda_programada", [("id", None)], "texto"),
    "perfiles_ronda": ("perfiles_ronda", [], "texto"),
    "guardar_perfil_ronda": ("guardar_perfil_ronda", [("nombre", None), ("instagram", ""), ("facebook", "")], "texto"),
}


def contrato_del_catalogo():
    return {h.nombre: (h.puente, [(p.nombre, None if p.obligatorio else p.defecto) for p in h.parametros], h.respuesta)
            for h in herramientas.HERRAMIENTAS}


class CatalogoTests(unittest.TestCase):
    def test_las_22_herramientas_de_siempre(self):
        self.assertEqual(contrato_del_catalogo(), CONTRATO)

    def test_cada_herramienta_tiene_su_metodo_en_el_puente_con_los_mismos_parametros(self):
        for h in herramientas.HERRAMIENTAS:
            with self.subTest(herramienta=h.nombre):
                metodo = getattr(ClaudeBridge, "t_" + h.puente, None)
                self.assertIsNotNone(metodo, f"el puente no tiene t_{h.puente}")
                firma = list(inspect.signature(metodo).parameters.values())[1:]
                self.assertEqual([p.name for p in firma], [p.nombre for p in h.parametros])
                for p, q in zip(firma, h.parametros):
                    self.assertEqual(p.default is inspect.Parameter.empty, q.obligatorio, p.name)
                    if not q.obligatorio:
                        self.assertEqual(p.default, q.defecto, p.name)

    def test_permisos(self):
        self.assertEqual(herramientas.puentes(permiso="admin"), {"shell", "instalar_apk", "enviar_archivo"})
        self.assertEqual(herramientas.puentes(permiso="rutinas"),
                         {"ronda_completa", "programar_ronda", "borrar_ronda_programada", "guardar_perfil_ronda"})
        self.assertEqual(herramientas.puentes(toca_pantalla=True),
                         {"tocar", "deslizar", "mantener", "tecla", "escribir", "abrir_app"})

    def test_argumentos_con_valores_por_defecto(self):
        h = herramientas.POR_NOMBRE["ronda_completa"]
        self.assertEqual(herramientas.argumentos(h, {"perfil": "santiago"}),
                         {"perfil": "santiago", "instagram": "", "facebook": "", "etapas": "", "numero_post": 0,
                          "series": []})
        with self.assertRaises(ValueError):
            herramientas.argumentos(herramientas.POR_NOMBRE["tocar"], {"x": 1, "y": 2})

    def test_asistente_usa_el_catalogo_y_esperar(self):
        self.assertEqual([t["name"] for t in assistant.TOOLS], [h.nombre for h in herramientas.HERRAMIENTAS] + ["esperar"])
        self.assertEqual(assistant.BRIDGE_NAMES["pulsacion_larga"], "mantener")
        tocar = next(t for t in assistant.TOOLS if t["name"] == "tocar")
        self.assertEqual(tocar["input_schema"]["required"], ["series", "x", "y"])
        self.assertIn("ronda_completa", assistant.BRIDGE_NAMES)  # auditoría 24

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "este Python no tiene el paquete mcp")
    def test_servidor_mcp_del_proyecto_ofrece_el_catalogo(self):
        spec = importlib.util.spec_from_file_location("servidor_prueba", MCP_PROYECTO)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        lista = asyncio.run(modulo.mcp.list_tools())
        self.assertEqual([t.name for t in lista], list(CONTRATO))
        tocar = next(t for t in lista if t.name == "tocar")
        esquema = tocar.model_dump(by_alias=True).get("inputSchema") or tocar.model_dump()["input_schema"]
        self.assertEqual(esquema["required"], ["series", "x", "y"])
        enviados = []
        modulo.call = lambda tool, **args: enviados.append((tool, args)) or "ok"
        self.assertEqual(modulo.ronda_completa("santiago"), "ok")
        self.assertEqual(enviados, [("ronda_completa", {"perfil": "santiago", "instagram": "", "facebook": "",
                                                        "etapas": "", "numero_post": 0, "series": []})])

    @unittest.skipUnless(MCP_GLOBAL.exists(), "no está el lanzador de Downloads\\controlbot")
    def test_el_de_controlbot_solo_lanza_el_del_proyecto(self):
        texto = MCP_GLOBAL.read_text(encoding="utf-8")
        self.assertIn(str(MCP_PROYECTO), texto)
        self.assertIn("runpy.run_path", texto)
        self.assertNotIn("@mcp.tool", texto)


class FalsoCtrl:
    def __init__(self):
        self.devices = {s: SimpleNamespace(serial=s, model="M", transport="usb", state="device") for s in "ABC"}
        self.toques = []

    def ready(self):
        return list(self.devices)

    def display_name(self, s):
        return f"Tel {s}"

    def ref_size(self, s):
        return (1080, 2400)

    def tap(self, ref, serials, x, y, esperar=0):
        self.toques.append((ref, list(serials), esperar))

    def text(self, serials, texto, esperar=0):
        return {s: "ok" for s in serials}


class PuenteTests(unittest.TestCase):
    def setUp(self):
        self.ctrl = FalsoCtrl()
        self.ocupacion = ocupacion.Ocupacion()
        self.avisos, self.ordenes = [], []
        self.perms = {"control": True, "admin": False, "rutinas": False}
        self.puente = ClaudeBridge(self.ctrl, 0, self.perms, on_event=self.ordenes.append,
                                   actions={"ronda_completa": lambda **k: {"lanzada": True}},
                                   ocupacion=self.ocupacion, notice=self.avisos.append)

    def test_rutinas_piden_su_permiso(self):  # auditoría 21
        with self.assertRaises(PermissionError) as error:
            self.puente.dispatch("ronda_completa", {"perfil": "x"})
        self.assertIn("rutinas", str(error.exception))
        self.perms["rutinas"] = True
        self.assertEqual(self.puente.dispatch("ronda_completa", {"perfil": "x"}), {"lanzada": True})

    def test_estado_y_detener_no_piden_el_permiso_de_rutinas(self):
        self.puente.actions["detener_ronda"] = lambda: {"detenida": True}
        self.assertEqual(self.puente.dispatch("detener_ronda", {}), {"detenida": True})

    def test_toque_sin_ocupados_igual_que_siempre_y_espera_la_entrega(self):  # auditoría 20
        self.assertEqual(self.puente.dispatch("tocar", {"series": [], "x": 10, "y": 20}), "toque en (10, 20) en 3 teléfono(s)")
        self.assertGreater(self.ctrl.toques[0][2], 0)

    def test_toque_salta_los_ocupados_y_avisa(self):  # auditoría 19
        self.ocupacion.tomar(self, "la rutina «Ronda completa»", ["A"])
        r = self.puente.dispatch("tocar", {"series": ["A", "B"], "x": 10, "y": 20})
        self.assertEqual(self.ctrl.toques, [("A", ["B"], 120)])  # la referencia sigue siendo A
        self.assertTrue(r.startswith("toque en (10, 20) en 1 teléfono(s). No se hizo en Tel A"), r)
        self.assertIn("Ronda completa", self.avisos[0])
        texto = self.puente.dispatch("escribir", {"series": ["A", "B"], "texto": "hola"})
        self.assertEqual(texto["B"], "ok")
        self.assertTrue(texto["A"].startswith("no se hizo: lo usa la rutina"))

    def test_todos_ocupados_es_error(self):
        self.ocupacion.tomar(self, "la macro «M»", ["A", "B", "C"])
        with self.assertRaises(RuntimeError):
            self.puente.dispatch("tecla", {"series": ["todos"], "tecla": "atras"})
        self.assertEqual(self.ctrl.toques, [])


class OcupacionTests(unittest.TestCase):
    def test_tomar_y_soltar(self):
        o, rutina, macro = ocupacion.Ocupacion(), object(), object()
        self.assertEqual(o.tomar(rutina, "la rutina «R»", ["A", "B"]), (["A", "B"], {}))
        self.assertEqual(o.tomar(macro, "la macro «M»", ["B", "C"]), (["C"], {"B": "la rutina «R»"}))
        self.assertTrue(o.hay_alguno())
        o.soltar(rutina)
        self.assertEqual(o.foto(), {"C": "la macro «M»"})
        o.soltar(macro)
        self.assertFalse(o.hay_alguno())


class EntregaTests(unittest.TestCase):
    def test_put_avisa_cuando_ya_se_mando(self):  # auditoría 20
        mandados = []
        entrega = Delivery(lambda s, c: mandados.append((s, c)))
        hechos = [entrega.put("A", "input tap 1 2", 0.05), entrega.put("B", "input tap 3 4", 0.1)]
        self.assertTrue(esperar_entregas(hechos, 5))
        self.assertEqual(len(mandados), 2)

    def test_un_fallo_tambien_cuenta_como_llegado(self):
        def falla(s, c):
            raise RuntimeError("offline")
        entrega = Delivery(falla)
        errores = []
        entrega.on_error = lambda s, e: errores.append(s)
        self.assertTrue(esperar_entregas([entrega.put("A", "x")], 5))
        self.assertEqual(errores, ["A"])

    def test_tope_de_espera(self):
        lento = threading.Event()
        inicio = time.monotonic()
        self.assertFalse(esperar_entregas([lento], 0.2))
        self.assertLess(time.monotonic() - inicio, 1)


class AsistenteTests(unittest.TestCase):
    def test_detener_corta_entre_herramientas(self):  # auditoría 24
        hechas = []

        def dispatch(puente, args):
            hechas.append(puente)
            asistente.stop_requested = True  # el usuario pulsa Detener durante la primera
            return "ok"
        asistente = assistant.Assistant(dispatch, on_event=lambda *a: None, client=MagicMock())
        bloques = [SimpleNamespace(type="tool_use", id=f"t{i}", name="tocar", input={"series": ["A"], "x": 1, "y": 2})
                   for i in range(3)]
        respuesta = SimpleNamespace(content=bloques, stop_reason="tool_use",
                                    usage=SimpleNamespace(input_tokens=1, output_tokens=1))
        asistente.client.beta.messages.create.return_value = respuesta
        asistente.messages = [{"role": "user", "content": "toca"}]
        asistente._loop()
        self.assertEqual(hechas, ["tocar"])
        resultados = asistente.messages[-1]["content"]
        self.assertEqual([r["tool_use_id"] for r in resultados], ["t0", "t1", "t2"])
        self.assertTrue(resultados[1]["is_error"])


class ReinicioAdbTests(unittest.TestCase):  # auditoría 22
    def test_no_reinicia_con_una_rutina_y_si_al_terminar(self):
        from core.adb import AdbHung
        from core.controller import Controller, HUNG_CHECKS
        ctrl = Controller.__new__(Controller)
        ctrl._servers_checked, ctrl._hung_checks, ctrl.devices = 0, HUNG_CHECKS - 1, {}
        ctrl.reinicio_pendiente, avisos, reinicios = False, [], []
        ctrl.notice = avisos.append
        ctrl.restart_adb = lambda: reinicios.append(1)
        ctrl.adb = SimpleNamespace(refresh_servers=MagicMock(side_effect=AdbHung("adb no responde")), devices=lambda: [])
        rutina = [True]
        ctrl.en_rutina = lambda: rutina[0]
        with self.assertRaises(AdbHung):
            ctrl.refresh()
        self.assertEqual(reinicios, [])
        self.assertTrue(ctrl.reinicio_pendiente)
        self.assertTrue(avisos[0].startswith("Aviso:"))
        rutina[0] = False
        ctrl.adb.refresh_servers = MagicMock()
        ctrl.refresh()
        self.assertEqual(reinicios, [1])


if __name__ == "__main__":
    unittest.main()
