"""Teléfonos en tandas (de N en N), añadido el 30-11-2026. Sin teléfonos:
python -B -m unittest discover -s tests -p test_tandas.py -v"""
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import motor
from core.script_store import RunHistory
from test_scripts import FakeCtrl, WorkspaceCase, routine


class Medidor:
    """Cuenta cuántos teléfonos corren a la vez y cuándo empieza y termina cada uno."""

    def __init__(self, segundos=.05, fallar=()):
        self.lock = threading.Lock()
        self.activos = self.maximo = 0
        self.tiempos = {}
        self.llamadas = []
        self.segundos = segundos
        self.fallar = set(fallar)

    def __call__(self, tel, p):
        with self.lock:
            self.activos += 1
            self.maximo = max(self.maximo, self.activos)
            self.llamadas.append(tel.serie)
            inicio = time.monotonic()
        time.sleep(self.segundos)
        with self.lock:
            self.activos -= 1
            self.tiempos.setdefault(tel.serie, []).append((inicio, time.monotonic()))
            falla = tel.serie in self.fallar
            self.fallar.discard(tel.serie)  # solo falla la primera vez
        if falla:
            raise RuntimeError("fallo simulado")
        return [{"resultado": "ok"}]


def series(n):
    return [f"p{i:02d}" for i in range(n)]


class TandasTests(WorkspaceCase):
    def correr(self, fn, telefonos, espera=10, **kw):
        eventos = []
        ctrl = FakeCtrl(telefonos)
        run = motor.Ejecucion(ctrl, self.cfg, routine(fn), telefonos, {}, validar=False,
                              on_event=lambda *e: eventos.append(e), **kw)
        run.start().thread.join(espera)
        self.assertFalse(run.activa)
        return run, eventos

    def test_de_10_en_10(self):
        medidor = Medidor()
        telefonos = series(25)
        run, eventos = self.correr(medidor, telefonos, por_tanda=10)
        self.assertEqual(run.fallidos, [])
        self.assertEqual(run.completados, {s: 1 for s in telefonos})
        self.assertEqual(medidor.maximo, 10)
        tandas = [telefonos[:10], telefonos[10:20], telefonos[20:]]
        for anterior, siguiente in zip(tandas, tandas[1:]):
            fin = max(medidor.tiempos[s][0][1] for s in anterior)
            inicio = min(medidor.tiempos[s][0][0] for s in siguiente)
            self.assertLessEqual(fin, inicio)
        logs = [d for k, d in eventos if k == "log"]
        self.assertIn("de 10 en 10", logs[0])
        self.assertIn("Tanda 1/3: 10 teléfono(s) a la vez", logs)
        self.assertIn("Tanda 3/3: 5 teléfono(s) a la vez", logs)
        estados = [d for k, d in eventos if k == "estado"]
        self.assertIn(("p10", "esperando tanda 2"), estados)
        self.assertIn(("p24", "esperando tanda 3"), estados)

    def test_dentro_de_la_tanda_van_a_la_vez(self):
        barrera = threading.Barrier(10)
        def fn(tel, p):
            barrera.wait(timeout=2)  # solo pasa si los 10 de la tanda corren juntos
            return []
        run, _ = self.correr(fn, series(20), por_tanda=10)
        self.assertEqual(run.fallidos, [])
        self.assertTrue(run.paralelo)

    def test_menos_telefonos_que_la_tanda(self):
        medidor = Medidor()
        run, eventos = self.correr(medidor, series(4), por_tanda=10)
        self.assertEqual(medidor.maximo, 4)
        self.assertEqual(run.fallidos, [])
        self.assertFalse(any(k == "log" and str(d).startswith("Tanda ") for k, d in eventos))

    def test_detener_no_arranca_las_tandas_siguientes(self):
        listo, llamadas = {}, []
        def fn(tel, p):
            llamadas.append(tel.serie)
            listo["run"].detener()  # los demás de la tanda 1 se paran en su siguiente comprobación
            return []
        telefonos = series(25)
        ctrl = FakeCtrl(telefonos)
        run = motor.Ejecucion(ctrl, self.cfg, routine(fn), telefonos, {}, validar=False, por_tanda=10)
        listo["run"] = run
        run.start().thread.join(10)
        self.assertFalse(run.activa)
        self.assertTrue(llamadas)
        self.assertTrue(set(llamadas) <= set(telefonos[:10]))
        self.assertEqual({run.estado[s] for s in telefonos[10:]}, {"detenido"})
        self.assertIn("detenida", run.resumen)

    def test_reintentos_tambien_en_tandas(self):
        medidor = Medidor(fallar={"p01", "p03", "p05", "p07", "p09", "p11", "p02"})
        telefonos = series(12)
        run, _ = self.correr(medidor, telefonos, por_tanda=5, reintentos=1, pausa_reintentos=1)
        self.assertEqual(run.fallidos, [])
        self.assertEqual(run.completados, {s: 1 for s in telefonos})
        self.assertLessEqual(medidor.maximo, 5)
        self.assertEqual(len(medidor.llamadas), 12 + 7)

    def test_ciclos_en_tandas(self):
        medidor = Medidor(segundos=.01)
        telefonos = series(7)
        run, _ = self.correr(medidor, telefonos, por_tanda=3, ciclos=2, pausa_ciclos=0)
        self.assertEqual(run.completados, {s: 2 for s in telefonos})
        self.assertLessEqual(medidor.maximo, 3)

    def test_modos_de_antes_no_cambian(self):
        medidor = Medidor(segundos=.01)
        telefonos = series(6)
        run, _ = self.correr(medidor, telefonos)
        self.assertEqual(medidor.llamadas, telefonos)  # uno a uno, en orden
        self.assertEqual(medidor.maximo, 1)
        self.assertEqual(run.por_tanda, 0)
        barrera = threading.Barrier(6)
        run, _ = self.correr(lambda tel, p: barrera.wait(timeout=2) and [], telefonos, paralelo=True)
        self.assertEqual(run.fallidos, [])  # todos a la vez

    def test_historial_guarda_la_tanda(self):
        run, _ = self.correr(Medidor(segundos=.01), series(3), por_tanda=10)
        historia = RunHistory.list(self.cfg["script_history_dir"])[0]
        self.assertEqual(historia["options"]["batch"], 10)
        self.assertTrue(historia["options"]["parallel"])

    def test_validar_tanda(self):
        for bueno, esperado in [(10, 10), ("10", 10), (" 7 ", 7), (0, 0), (1000, 1000)]:
            self.assertEqual(motor.validar_tanda(bueno), esperado)
        for malo in (True, False, -1, "2.5", "diez", "", 1001, None):
            with self.subTest(malo=malo), self.assertRaises(ValueError):
                motor.validar_tanda(malo)
        with self.assertRaises(ValueError):
            motor.Ejecucion(FakeCtrl(), self.cfg, routine(lambda t, p: []), ["a"], {}, validar=False,
                            historial=False, por_tanda="diez")


class EnvioDeMensajeTandasTests(unittest.TestCase):
    """«Envío de mensaje» necesita a todos los teléfonos a la vez: con tandas que parten la granja, se niega."""

    @classmethod
    def setUpClass(cls):
        ruta = Path(__file__).resolve().parents[1] / "scripts" / "_envio_de_mensaje.py"
        cls.envio = motor.Script(str(ruta)).modulo

    def ejecutar(self, por_tanda, telefonos):
        run = SimpleNamespace(paralelo=True, por_tanda=por_tanda, serials=telefonos)
        return self.envio.ejecutar(SimpleNamespace(_run=run, serie=telefonos[0]), dict(self.envio.PARAMETROS))

    def test_tandas_que_parten_la_granja(self):
        with self.assertRaisesRegex(motor.NoReintentable, "no «En tandas»"):
            self.ejecutar(10, series(25))

    def test_una_sola_tanda_no_se_rechaza(self):
        try:
            self.ejecutar(10, series(6))
        except motor.NoReintentable as e:
            self.assertNotIn("tandas", str(e))
        except Exception:
            pass  # el teléfono falso no sabe hacer nada más: basta con que no lo rechace por las tandas


if __name__ == "__main__":
    unittest.main()
