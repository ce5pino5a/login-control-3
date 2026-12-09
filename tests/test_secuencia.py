"""Rutinas por etapas y «Ronda completa» (3-12-2026). Sin teléfonos:
python -B -m unittest discover -s tests -p test_secuencia.py -v"""
import json
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import historial, motor, ronda_claude, secuencia
from core.bridge import ClaudeBridge
from core.script_store import RunHistory, ScriptStore
from test_scripts import FakeCtrl, WorkspaceCase

RAIZ = Path(__file__).resolve().parents[1]
IG, FB = "com.instagram.android", "com.facebook.katana"


class CtrlApps(FakeCtrl):
    """Teléfonos con distintas apps instaladas."""

    def __init__(self, apps):
        super().__init__(list(apps))
        self.apps = apps

    def shell(self, serial, command, **kwargs):
        if command.startswith("pm list packages"):
            paquete = command.split()[-1]
            return f"package:{paquete}" if paquete in self.apps[serial] else ""
        return super().shell(serial, command, **kwargs)


class Registro:
    def __init__(self):
        self.lock = threading.Lock()
        self.llamadas = []  # (etapa, serie, inicio, fin, params)

    def script(self, archivo, parametros=None, paquete="", segundos=.03, validar=None, fallar=(), mensaje="fallo simulado"):
        def ejecutar(tel, p):
            inicio = time.monotonic()
            time.sleep(segundos)
            with self.lock:
                self.llamadas.append((archivo, tel.serie, inicio, time.monotonic(), dict(p)))
            if tel.serie in fallar:
                raise motor.NoReintentable(mensaje)
            return [{"cuenta": "x", "estado": "correcto"}]
        return SimpleNamespace(archivo=archivo, nombre=archivo[:-3], parametros=dict(parametros or {"cuentas": ["def"]}),
                               paquete=paquete, validar=validar or (lambda p: None), modulo=SimpleNamespace(ejecutar=ejecutar))


def rutina(etapas, validar=lambda p: None):
    return SimpleNamespace(archivo="rutina.py", nombre="Rutina", parametros={"perfil": "x"}, paquete="",
                           validar=validar, modulo=SimpleNamespace(SECUENCIA=True, etapas=lambda p: etapas,
                                                                   ejecutar=lambda tel, p: None))


class SecuenciaTests(WorkspaceCase):
    def correr(self, rutina_, scripts, telefonos=None, ctrl=None, opciones=None, preset=None, espera=20):
        eventos = []
        ctrl = ctrl or FakeCtrl(telefonos or ["a", "b", "c"])
        seq = secuencia.Secuencia(ctrl, self.cfg, rutina_, ctrl.ready(), {"perfil": "x"},
                                  {"parallel": True, **(opciones or {})}, obtener_script=scripts.get,
                                  preset=preset or (lambda archivo: {}), on_event=lambda *e: eventos.append(e),
                                  pausa_etapas=0)
        seq.start().thread.join(espera)
        self.assertFalse(seq.activa)
        return seq, eventos

    def test_etapas_en_orden_y_la_siguiente_espera_a_todos(self):
        r = Registro()
        scripts = {"uno.py": r.script("uno.py", segundos=.05), "dos.py": r.script("dos.py", segundos=.01)}
        seq, eventos = self.correr(rutina([{"titulo": "Uno", "script": "uno.py"}, {"titulo": "Dos", "script": "dos.py"}]),
                                   scripts, ["a", "b", "c", "d"])
        fin_uno = max(f for e, _, _, f, _ in r.llamadas if e == "uno.py")
        inicio_dos = min(i for e, _, i, _, _ in r.llamadas if e == "dos.py")
        self.assertLessEqual(fin_uno, inicio_dos)
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "dos.py"), ["a", "b", "c", "d"])
        self.assertIn("terminada · 2 de 2 etapas hechas", seq.resumen)
        self.assertEqual([d for k, d in eventos if k == "fin"], [seq.resumen])  # un solo fin: el de la rutina
        self.assertEqual(seq.completados, {s: 2 for s in "abcd"})
        self.assertEqual(seq.fallidos, [])

    def test_parametros_por_defecto_guardados_y_de_la_etapa(self):
        r = Registro()
        scripts = {"uno.py": r.script("uno.py", parametros={"cuentas": ["def"], "posts": 5, "repost": True})}
        preset = {"uno.py": {"params": {"cuentas": ["guardada"], "posts": 20, "ajeno": 1}}}
        self.correr(rutina([{"titulo": "Uno", "script": "uno.py", "params": {"cuentas": ["perfil"]}}]), scripts, ["a"],
                    preset=lambda archivo: preset.get(archivo, {}))
        self.assertEqual(r.llamadas[0][4], {"cuentas": ["perfil"], "posts": 20, "repost": True})

    def test_telefonos_sin_la_app_se_saltan_esa_etapa(self):
        r = Registro()
        ctrl = CtrlApps({"a": {IG, FB}, "b": {IG}, "c": set()})
        scripts = {"ig.py": r.script("ig.py", paquete=IG), "fb.py": r.script("fb.py", paquete=FB)}
        seq, eventos = self.correr(rutina([{"titulo": "IG", "script": "ig.py"}, {"titulo": "FB", "script": "fb.py"}]),
                                   scripts, ctrl=ctrl)
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "ig.py"), ["a", "b"])
        self.assertEqual([s for e, s, *_ in r.llamadas if e == "fb.py"], ["a"])
        self.assertTrue(any(k == "estado" and d == ("c", "sin la app de «IG»: se salta") for k, d in eventos))
        self.assertEqual([x["sin_app"] for x in seq.resultados], [1, 2])

    def test_ningun_telefono_con_la_app_y_etapa_omitida(self):
        r = Registro()
        ctrl = CtrlApps({"a": {IG}})
        scripts = {"fb.py": r.script("fb.py", paquete=FB), "ig.py": r.script("ig.py", paquete=IG)}
        seq, eventos = self.correr(rutina([{"titulo": "FB", "script": "fb.py"},
                                           {"titulo": "Envío FB", "omitida": "sin perfil de Facebook"},
                                           {"titulo": "IG", "script": "ig.py"}]), scripts, ctrl=ctrl)
        self.assertEqual([e for e, *_ in r.llamadas], ["ig.py"])
        self.assertEqual([x["resultado"] for x in seq.resultados][:2], ["omitida", "omitida"])
        self.assertIn("se salta (sin perfil de Facebook)", " ".join(d for k, d in eventos if k == "log"))
        self.assertIn("1 de 3 etapas hechas", seq.resumen)

    def test_todos_a_la_vez_aunque_la_rutina_vaya_de_uno_en_uno(self):
        barrera = threading.Barrier(3)
        def ejecutar(tel, p):
            barrera.wait(timeout=3)  # solo pasa si los tres van juntos
            return []
        envio = SimpleNamespace(archivo="envio.py", nombre="Envío", parametros={}, paquete="", validar=lambda p: None,
                                modulo=SimpleNamespace(ejecutar=ejecutar))
        r = Registro()
        scripts = {"uno.py": r.script("uno.py"), "envio.py": envio}
        seq, _ = self.correr(rutina([{"titulo": "Uno", "script": "uno.py"},
                                     {"titulo": "Envío", "script": "envio.py", "todos_a_la_vez": True}]),
                             scripts, opciones={"parallel": False, "batch": 0})
        self.assertIn("terminada", seq.resumen)
        seq2, _ = self.correr(rutina([{"titulo": "Envío", "script": "envio.py", "todos_a_la_vez": True}]),
                              {"envio.py": envio}, opciones={"parallel": True, "batch": 1})
        self.assertIn("terminada", seq2.resumen)

    def test_detener_corta_y_no_empieza_las_siguientes(self):
        r = Registro()
        listo = {}
        def ejecutar(tel, p):
            listo["seq"].detener()
            return []
        para = SimpleNamespace(archivo="para.py", nombre="Para", parametros={}, paquete="", validar=lambda p: None,
                               modulo=SimpleNamespace(ejecutar=ejecutar))
        ctrl = FakeCtrl(["a"])
        seq = secuencia.Secuencia(ctrl, self.cfg, rutina([{"titulo": "Para", "script": "para.py"},
                                                          {"titulo": "Dos", "script": "dos.py"}]),
                                  ["a"], {"perfil": "x"}, {}, obtener_script={"para.py": para, "dos.py": r.script("dos.py")}.get,
                                  pausa_etapas=0)
        listo["seq"] = seq
        seq.start().thread.join(10)
        self.assertEqual(r.llamadas, [])
        self.assertEqual(seq.resultados[-1]["resultado"], "no empezó (detenida)")
        self.assertIn("detenida", seq.resumen)

    def test_sin_sesion_se_salta_las_demas_etapas_de_esa_app(self):  # 4-12-2026
        r = Registro()
        sin_sesion = "Instagram no tiene una sesión abierta en este teléfono; no se hará nada"
        scripts = {"ig.py": r.script("ig.py", paquete=IG, fallar={"b"}, mensaje=sin_sesion),
                   "fb.py": r.script("fb.py", paquete=FB), "envio_ig.py": r.script("envio_ig.py", paquete=IG)}
        seq, eventos = self.correr(rutina([{"titulo": "IG", "script": "ig.py"}, {"titulo": "FB", "script": "fb.py"},
                                           {"titulo": "Envío IG", "script": "envio_ig.py"}]), scripts,
                                   ctrl=CtrlApps({s: {IG, FB} for s in "abc"}))
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "ig.py"), ["a", "b", "c"])
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "fb.py"), ["a", "b", "c"])  # otra app: sí
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "envio_ig.py"), ["a", "c"])
        self.assertTrue(any(k == "estado" and d == ("b", "sin sesión en la app de «Envío IG»: se salta")
                            for k, d in eventos))
        self.assertEqual([x.get("sin_sesion", 0) for x in seq.resultados], [1, 0, 1])
        self.assertEqual([x["con_error"] for x in seq.resultados], [0, 0, 0])
        self.assertIn("terminada · 3 de 3 etapas hechas", seq.resumen)  # sin sesión no es un error
        texto = historial.detalle({"nombre": "Rutina", "resultados": seq.resultados})
        self.assertIn("1 sin sesión", texto)

    def test_errores_de_una_etapa_no_paran_las_demas(self):
        r = Registro()
        scripts = {"uno.py": r.script("uno.py", fallar={"b"}), "dos.py": r.script("dos.py")}
        seq, _ = self.correr(rutina([{"titulo": "Uno", "script": "uno.py"}, {"titulo": "Dos", "script": "dos.py"}]),
                             scripts, ["a", "b"])
        self.assertEqual(sorted(s for e, s, *_ in r.llamadas if e == "dos.py"), ["a", "b"])
        self.assertIn("con errores", seq.resumen)
        self.assertEqual(seq.resultados[0]["con_error"], 1)

    def test_historial_de_la_rutina_y_de_cada_etapa(self):
        r = Registro()
        scripts = {"uno.py": r.script("uno.py"), "dos.py": r.script("dos.py")}
        seq, _ = self.correr(rutina([{"titulo": "Uno", "script": "uno.py"}, {"titulo": "Dos", "script": "dos.py"}]),
                             scripts, ["a"])
        filas = RunHistory.list(self.cfg["script_history_dir"])
        self.assertEqual(sorted(f["script"] for f in filas), ["dos.py", "rutina.py", "uno.py"])
        propia = next(f for f in filas if f["script"] == "rutina.py")
        self.assertEqual(propia["etapas"], ["Uno", "Dos"])
        self.assertEqual(propia["fallidos"], [])  # no se reintenta entera desde el historial
        self.assertEqual([x["historial"] for x in propia["resultados"]],
                         [next(f["id"] for f in filas if f["script"] == s) for s in ("uno.py", "dos.py")])

    def test_errores_antes_de_empezar(self):
        r = Registro()
        with self.assertRaisesRegex(ValueError, "pulsa ↻"):
            secuencia.Secuencia(FakeCtrl(["a"]), self.cfg, rutina([{"titulo": "X", "script": "no.py"}]), ["a"],
                                {"perfil": "x"}, {}, obtener_script={}.get, historial=False)
        def mal(p):
            raise ValueError("cuenta no válida")
        with self.assertRaisesRegex(ValueError, "etapa «Uno»: cuenta no válida"):
            secuencia.Secuencia(FakeCtrl(["a"]), self.cfg, rutina([{"titulo": "Uno", "script": "uno.py"}]), ["a"],
                                {"perfil": "x"}, {}, obtener_script={"uno.py": r.script("uno.py", validar=mal)}.get,
                                historial=False)
        with self.assertRaisesRegex(ValueError, "Horarios"):
            secuencia.Secuencia(FakeCtrl(["a"]), self.cfg, rutina([{"titulo": "Uno", "script": "uno.py"}]), ["a"],
                                {"perfil": "x"}, {"cycles": 3}, obtener_script={"uno.py": r.script("uno.py")}.get,
                                historial=False)

    def test_informe_para_claude(self):
        r = Registro()
        seq, _ = self.correr(rutina([{"titulo": "Uno", "script": "uno.py"}, {"titulo": "Dos", "omitida": "no hay"}]),
                             {"uno.py": r.script("uno.py")}, ["a", "b"])
        informe = seq.informe()
        self.assertFalse(informe["activa"])
        self.assertEqual([e["etapa"] for e in informe["etapas"]], ["Uno", "Dos"])
        self.assertEqual(informe["etapas"][1]["resultado"], "omitida")
        json.dumps(informe, ensure_ascii=False)  # Claude lo recibe como JSON


class RondaCompletaTests(unittest.TestCase):
    """El script real scripts/ronda_completa.py y sus etapas con los scripts reales."""

    @classmethod
    def setUpClass(cls):
        cls.script = motor.Script(str(RAIZ / "scripts" / "ronda_completa.py"))
        cls.mod = cls.script.modulo
        cls.perfiles = {"santiago": {"instagram": "santiagoealcala", "facebook": "santiago.alcala.56"},
                        "loginproject": {"instagram": "loginproject", "facebook": ""}}

    def resolver(self, **p):
        return self.mod.resolver({"perfil": "", "instagram": "", "facebook": "", **p}, self.perfiles)

    def test_es_una_secuencia(self):
        self.assertTrue(secuencia.es_secuencia(self.script))
        self.assertTrue(motor.listar(str(RAIZ / "scripts")))
        self.assertIn("ronda_completa.py", [a for a, s in motor.listar(str(RAIZ / "scripts")) if not isinstance(s, str)])

    def test_resolver_el_perfil(self):
        self.assertEqual(self.resolver(perfil="santiago")[:2], ("santiagoealcala", "santiago.alcala.56"))
        self.assertEqual(self.resolver(perfil="@SantiagoEAlcala")[:2], ("santiagoealcala", "santiago.alcala.56"))
        self.assertEqual(self.resolver(perfil="otra.cuenta")[:2], ("otra.cuenta", ""))
        self.assertEqual(self.resolver(perfil="https://www.instagram.com/otra.cuenta?utm=x")[:2], ("otra.cuenta", ""))
        self.assertEqual(self.resolver(perfil="https://www.facebook.com/profile.php?id=615")[:2],
                         ("", "https://www.facebook.com/profile.php?id=615"))
        self.assertEqual(self.resolver(perfil="santiago", facebook="otro.fb")[:2], ("santiagoealcala", "otro.fb"))
        self.assertEqual(self.resolver(perfil="loginproject", facebook="lp.fb")[:2], ("loginproject", "lp.fb"))

    def test_etapas_en_orden_y_sin_facebook_se_saltan(self):
        base = dict(self.mod.PARAMETROS, perfil="santiago")
        self.mod.cargar_perfiles, original = (lambda ruta=None: self.perfiles), self.mod.cargar_perfiles
        try:
            etapas = self.mod.etapas(base)
            self.assertEqual([e["titulo"] for e in etapas], ["Ronda Instagram", "Ronda Facebook",
                                                             "Envío de mensaje · Instagram", "Envío de mensaje · Facebook"])
            self.assertEqual(etapas[0]["params"], {"cuentas": ["santiagoealcala"]})
            self.assertEqual(etapas[3]["params"], {"red": "Facebook", "perfil": "santiago.alcala.56", "numero_post": 1})
            self.assertTrue(etapas[2]["todos_a_la_vez"] and etapas[3]["todos_a_la_vez"])
            sin_fb = self.mod.etapas(dict(self.mod.PARAMETROS, perfil="loginproject"))
            self.assertEqual([bool(e.get("omitida")) for e in sin_fb], [False, True, False, True])
            solo = self.mod.etapas(dict(self.mod.PARAMETROS, perfil="santiago", ronda_facebook=False, envio_instagram=False))
            self.assertEqual([e["titulo"] for e in solo], ["Ronda Instagram", "Envío de mensaje · Facebook"])
            for malo, texto in ((dict(base, ronda_instagram=False, ronda_facebook=False, envio_instagram=False,
                                      envio_facebook=False), "al menos una etapa"),
                                (dict(base, numero_post=0), "número post"), (dict(base, perfil=""), "perfil"),
                                (dict(base, perfil="nombre con espacios!"), "no parece un usuario")):
                with self.subTest(texto=texto), self.assertRaisesRegex(ValueError, texto):
                    self.mod.validar(malo)
        finally:
            self.mod.cargar_perfiles = original

    def test_varios_perfiles_uno_tras_otro(self):  # 3-12-2026
        self.mod.cargar_perfiles, original = (lambda ruta=None: self.perfiles), self.mod.cargar_perfiles
        try:
            self.assertEqual(self.mod.lista_perfiles(" santiago, loginproject;\n@Santiago ,, "), ["santiago", "loginproject"])
            self.assertEqual(self.mod.lista_perfiles("santiago"), ["santiago"])
            p = dict(self.mod.PARAMETROS, perfil="santiago, loginproject, https://www.facebook.com/otra.pagina")
            self.mod.validar(p)
            self.assertEqual([t[:3] for t in self.mod.resolver_todos(p)],
                             [("santiago", "santiagoealcala", "santiago.alcala.56"), ("loginproject", "loginproject", ""),
                              ("https://www.facebook.com/otra.pagina", "", "https://www.facebook.com/otra.pagina")])
            etapas = self.mod.etapas(p)
            self.assertEqual([e["titulo"] for e in etapas][:5],
                             ["santiago · Ronda Instagram", "santiago · Ronda Facebook",
                              "santiago · Envío de mensaje · Instagram", "santiago · Envío de mensaje · Facebook",
                              "loginproject · Ronda Instagram"])
            self.assertEqual(etapas[8]["titulo"], "facebook.com/otra.pagina · Ronda Instagram")
            self.assertEqual(len({e["titulo"] for e in etapas}), 12)  # títulos distintos: el informe los empareja
            self.assertEqual([bool(e.get("omitida")) for e in etapas],
                             [False] * 4 + [False, True, False, True] + [True, False, True, False])
            self.assertEqual(etapas[4]["params"], {"cuentas": ["loginproject"]})
            self.assertEqual(etapas[11]["params"]["perfil"], "https://www.facebook.com/otra.pagina")
            solo_ig = self.mod.etapas(dict(p, perfil="santiago, loginproject", ronda_facebook=False, envio_facebook=False))
            self.assertEqual([e["titulo"] for e in solo_ig],
                             ["santiago · Ronda Instagram", "santiago · Envío de mensaje · Instagram",
                              "loginproject · Ronda Instagram", "loginproject · Envío de mensaje · Instagram"])
            # Con un solo perfil (aunque sobre una coma) todo queda como antes.
            uno = self.mod.etapas(dict(self.mod.PARAMETROS, perfil="santiago,"))
            self.assertEqual(uno[0]["titulo"], "Ronda Instagram")
            self.assertEqual(self.mod.resolver_todos(dict(self.mod.PARAMETROS, perfil="santiago", facebook="otro.fb"))[0][1:3],
                             ("santiagoealcala", "otro.fb"))
            for malo, texto in ((dict(p, facebook="x.fb"), "solo valen con un perfil"),
                                (dict(p, perfil="santiago, santiagoealcala"), "son el mismo perfil"),
                                (dict(p, perfil="santiago, mal usuario!"), "«mal usuario!»: «mal usuario!» no parece"),
                                (dict(p, perfil=", ".join(f"cuenta{i}" for i in range(21))), "como mucho 20"),
                                (dict(p, perfil=" , ;"), "escribe el perfil")):
                with self.subTest(texto=texto), self.assertRaisesRegex(ValueError, texto):
                    self.mod.validar(malo)
        finally:
            self.mod.cargar_perfiles = original

    def test_las_etapas_reales_se_validan_con_sus_scripts(self):
        scripts = {a: s for a, s in motor.listar(str(RAIZ / "scripts")) if not isinstance(s, str)}
        self.mod.cargar_perfiles, original = (lambda ruta=None: self.perfiles), self.mod.cargar_perfiles
        try:
            with tempfile.TemporaryDirectory() as d:
                seq = secuencia.Secuencia(FakeCtrl(["a"]), {"script_history_dir": d}, self.script, ["a"],
                                          dict(self.mod.PARAMETROS, perfil="santiago"), {"parallel": True},
                                          obtener_script=scripts.get, historial=False)
            self.assertEqual([e.script.archivo for e in seq.etapas],
                             ["ronda_instagram.py", "ronda_facebook.py", "envio_de_mensaje.py", "envio_de_mensaje.py"])
            self.assertEqual(seq.etapas[1].params["cuentas"], ["santiago.alcala.56"])
            self.assertEqual(seq.etapas[2].params["red"], "Instagram")
            self.assertEqual((seq.etapas[0].paquete, seq.etapas[1].paquete), (IG, FB))
        finally:
            self.mod.cargar_perfiles = original

    def test_guardar_perfil_no_toca_los_demas(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "perfiles_ronda.json"
            ruta.write_text(json.dumps({"nota": "x", "perfiles": {"santiago": {"instagram": "s", "facebook": "f"}}}),
                            encoding="utf-8")
            self.mod.guardar_perfil("Nuevo", "@Nuevo.IG", "", ruta)
            self.mod.guardar_perfil("santiago", "", "otro.fb", ruta)
            self.assertEqual(self.mod.cargar_perfiles(ruta), {"santiago": {"instagram": "s", "facebook": "otro.fb"},
                                                              "nuevo": {"instagram": "nuevo.ig", "facebook": ""}})
            self.assertEqual(json.loads(ruta.read_text(encoding="utf-8"))["nota"], "x")
            with self.assertRaises(ValueError):
                self.mod.guardar_perfil("vacío", "", "", ruta)

    def test_el_archivo_de_perfiles_del_proyecto_se_lee(self):
        perfiles = self.mod.cargar_perfiles()
        self.assertIn("santiago", perfiles)
        self.assertEqual(perfiles["santiago"]["instagram"], "santiagoealcala")

    def test_en_una_ventana_sin_actualizar_no_hace_nada_en_el_telefono(self):
        with self.assertRaisesRegex(motor.NoReintentable, "cierra y vuelve a abrir"):
            self.mod.ejecutar(None, {})


class RondaClaudeTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.script = motor.Script(str(RAIZ / "scripts" / "ronda_completa.py"))
        self.lanzadas = []
        self.store = ScriptStore(self.root / "scripts_config.json")
        events = queue.Queue()
        app = SimpleNamespace(events=events, ctrl=FakeCtrl(["a", "b"]))
        tab = SimpleNamespace(app=app, store=self.store, run=None, refresh_schedule_window=lambda: None,
                              script_file=lambda archivo: self.script if archivo == "ronda_completa.py" else None,
                              stop=lambda: self.lanzadas.append("detener"))

        self.origenes = []

        def launch(script, serials, params, options, origen=None):  # origen: «lanzada por …» (auditoría 12)
            self.lanzadas.append((script.archivo, serials, params, options))
            self.origenes.append(origen)
            return SimpleNamespace(historial=SimpleNamespace(id="hist1"))
        tab.launch = launch
        self.tab, self.events = tab, events
        self.rc = ronda_claude.RondaClaude(tab)
        self.parar = threading.Event()
        self.bomba = threading.Thread(target=self.bombear, daemon=True)
        self.bomba.start()

    def tearDown(self):
        self.parar.set()
        super().tearDown()

    def bombear(self):  # hace de hilo de la interfaz: atiende los «done» como app.pump
        while not self.parar.is_set():
            try:
                evento = self.events.get(timeout=.05)
            except queue.Empty:
                continue
            evento[1](evento[2])

    def test_dias(self):
        casos = {"todos": [], "": [], "L-V": [0, 1, 2, 3, 4], "lunes a viernes": [0, 1, 2, 3, 4],
                 "de lunes a viernes": [0, 1, 2, 3, 4], "L M X": [0, 1, 2], "l,m,x": [0, 1, 2],
                 "fin de semana": [5, 6], "sábado y domingo": [5, 6], "sábados y domingos": [5, 6],
                 "Miércoles": [2], "V-L": [0, 4, 5, 6], "entre semana": [0, 1, 2, 3, 4], "L M X J V S D": []}
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(ronda_claude.dias_de(texto), esperado)
        for malo in ("mañana", "lunes-jueves-x", "[9]"):
            with self.subTest(malo=malo), self.assertRaises(ValueError):
                ronda_claude.dias_de(malo)
        self.assertEqual(ronda_claude.dias_de([4, 0]), [0, 4])

    def test_etapas(self):
        self.assertEqual(ronda_claude.etapas_de(""), {})
        self.assertEqual(ronda_claude.etapas_de("todas"), {e: True for e in ronda_claude.ETAPAS})
        self.assertEqual(ronda_claude.etapas_de("instagram, envío de mensaje"),
                         {"ronda_instagram": True, "ronda_facebook": False, "envio_instagram": True, "envio_facebook": True})
        self.assertEqual(ronda_claude.etapas_de("solo facebook"),
                         {"ronda_instagram": False, "ronda_facebook": True, "envio_instagram": False, "envio_facebook": False})
        with self.assertRaisesRegex(ValueError, "etapa desconocida"):
            ronda_claude.etapas_de("tiktok")

    def test_lanzar_con_solo_el_perfil(self):
        r = self.rc.lanzar("santiago")
        archivo, serials, params, opciones = self.lanzadas[0]
        self.assertEqual((archivo, serials), ("ronda_completa.py", ["a", "b"]))
        self.assertEqual(params["perfil"], "santiago")
        self.assertTrue(all(params[e] for e in ronda_claude.ETAPAS))
        self.assertEqual(opciones["cycles"], 1)
        self.assertTrue(opciones["parallel"])
        self.assertEqual((r["instagram"], r["facebook"]), ("santiagoealcala", "santiago.alcala.56"))
        self.assertEqual(len(r["etapas"]), 4)
        self.assertEqual(r["historial"], "hist1")
        self.assertEqual(self.origenes, ["Claude"])  # la ventana muestra «lanzada por Claude»

    def test_lanzar_y_programar_varios_perfiles(self):  # 3-12-2026
        r = self.rc.lanzar("santiago, loginproject")
        params = self.lanzadas[0][2]
        self.assertEqual(params["perfil"], "santiago, loginproject")
        self.assertEqual((r["instagram"], r["facebook"]), ("santiagoealcala, loginproject", "santiago.alcala.56, —"))
        self.assertEqual([x["perfil"] for x in r["perfiles"]], ["santiago", "loginproject"])
        self.assertEqual(len(r["etapas"]), 8)
        self.assertTrue(r["etapas"][0].startswith("santiago · "))
        self.assertIn("uno tras otro", r["orden"])
        t = self.rc.programar("santiago, loginproject", "07:05")
        self.assertEqual(t["nombre"], "Ronda completa · santiago, loginproject")
        self.assertEqual(self.store.tasks()[0]["params"]["perfil"], "santiago, loginproject")
        with self.assertRaisesRegex(ValueError, "solo valen con un perfil"):
            self.rc.lanzar("santiago, loginproject", facebook="otro.fb")
        # Con un perfil, la respuesta no cambia: sin «perfiles» ni «orden».
        uno = self.rc.lanzar("santiago")
        self.assertNotIn("perfiles", uno)
        self.assertNotIn("orden", uno)

    def test_lanzar_con_la_configuracion_guardada_de_la_rutina(self):
        self.store.save_preset("ronda_completa.py", dict(self.script.parametros, envio_facebook=False, numero_post=2),
                               {"parallel": True, "batch": 10, "cycles": 1, "pause": 30, "preflight": True,
                                "retries": 1, "retry_pause": 5})
        self.rc.lanzar("loginproject", etapas="", series=["b"])
        _, serials, params, opciones = self.lanzadas[0]
        self.assertEqual(serials, ["b"])
        self.assertFalse(params["envio_facebook"])
        self.assertEqual(params["numero_post"], 2)
        self.assertEqual((opciones["batch"], opciones["retries"]), (10, 1))
        self.rc.lanzar("loginproject", etapas="instagram", numero_post=3)
        params = self.lanzadas[1][2]
        self.assertEqual([params[e] for e in ronda_claude.ETAPAS], [True, False, False, False])
        self.assertEqual(params["numero_post"], 3)

    def test_errores_que_llegan_a_claude(self):
        with self.assertRaisesRegex(ValueError, "no están conectados: z"):
            self.rc.lanzar("santiago", series=["z"])
        with self.assertRaisesRegex(ValueError, "no parece un usuario"):
            self.rc.lanzar("no vale!")
        self.tab.script_file = lambda archivo: None
        with self.assertRaisesRegex(RuntimeError, "pulsa ↻"):
            self.rc.lanzar("santiago")
        self.assertEqual(self.lanzadas, [])

    def test_programar_listar_y_borrar(self):
        r = self.rc.programar("santiago", "7:05", "lunes a viernes")
        self.assertTrue(r["programada"])
        tarea = self.store.tasks()[0]
        self.assertEqual((tarea["script"], tarea["hora"], tarea["dias"], tarea["series"], tarea["activa"]),
                         ("ronda_completa.py", "07:05", [0, 1, 2, 3, 4], [], True))
        self.assertEqual(tarea["params"]["perfil"], "santiago")
        self.assertEqual(tarea["nombre"], "Ronda completa · santiago")
        lista = self.rc.programadas()
        self.assertEqual([(t["id"], t["perfil"], t["dias"]) for t in lista], [(tarea["id"], "santiago", "L M X J V")])
        self.assertIn("borrada", self.rc.borrar(tarea["id"]))
        self.assertEqual(self.store.tasks(), [])
        with self.assertRaisesRegex(ValueError, "no hay ninguna tarea"):
            self.rc.borrar("nada")
        with self.assertRaisesRegex(ValueError, "HH:MM"):
            self.rc.programar("santiago", "25:00")

    def test_estado_y_detener(self):
        self.assertFalse(self.rc.estado()["activa"])
        self.assertIn("no hay ninguna rutina", self.rc.detener())
        self.tab.run = SimpleNamespace(activa=True, informe=lambda: {"activa": True, "etapa_en_curso": "2/4 Ronda Facebook"})
        self.assertEqual(self.rc.estado()["etapa_en_curso"], "2/4 Ronda Facebook")
        self.assertIn("detenida", self.rc.detener())
        self.assertEqual(self.lanzadas, ["detener"])


class PuenteTests(unittest.TestCase):
    def test_las_herramientas_nuevas_llegan_a_la_pestana(self):
        llamadas = []
        acciones = {n: (lambda n: lambda **a: llamadas.append((n, a)) or "ok")(n)
                    for n in ronda_claude.RondaClaude(SimpleNamespace(app=None)).acciones()}
        # Auditoría 21: lanzar y programar rutinas pide su propio permiso («rutinas», apagado por defecto).
        sin_rutinas = ClaudeBridge(FakeCtrl(), 0, {"control": True, "admin": False}, lambda t: None, acciones)
        with self.assertRaisesRegex(PermissionError, "lance y programe rutinas"):
            sin_rutinas.dispatch("ronda_completa", {"perfil": "santiago"})
        self.assertEqual(llamadas, [])
        puente = ClaudeBridge(FakeCtrl(), 0, {"control": True, "admin": False, "rutinas": True}, lambda t: None,
                              acciones)
        self.assertEqual(puente.dispatch("ronda_completa", {"perfil": "santiago"}), "ok")
        puente.dispatch("programar_ronda", {"perfil": "s", "hora": "09:00", "dias": "L-V"})
        puente.dispatch("borrar_ronda_programada", {"id": "x1"})
        self.assertEqual(llamadas[0], ("ronda_completa", {"perfil": "santiago", "instagram": "", "facebook": "",
                                                          "etapas": "", "numero_post": 0, "series": None}))
        self.assertEqual(llamadas[1][1]["dias"], "L-V")
        self.assertEqual(llamadas[2], ("borrar_ronda_programada", {"id": "x1"}))
        sin = ClaudeBridge(FakeCtrl(), 0, {"control": True, "admin": False}, lambda t: None, {})
        with self.assertRaisesRegex(RuntimeError, "vuelve a abrirla"):
            sin.dispatch("estado_ronda", {})
        apagado = ClaudeBridge(FakeCtrl(), 0, {"control": False, "admin": False}, lambda t: None, acciones)
        with self.assertRaises(PermissionError):
            apagado.dispatch("ronda_completa", {"perfil": "santiago"})


if __name__ == "__main__":
    unittest.main()
