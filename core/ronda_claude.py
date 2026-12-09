"""Lo que Claude puede pedir a la pestaña Scripts (3-12-2026): lanzar, seguir, detener y programar la «Ronda
completa» con solo el perfil, y la lista de perfiles (perfiles_ronda.json).

El puente (core/bridge.py) llama a estas funciones desde su hilo; lo que toca la ventana (lanzar, detener, guardar
horarios) pasa al hilo de la interfaz con la cola de eventos de app.py. Las tareas programadas son las mismas que
«Horarios» de Scripts: corren a su hora con la ventana abierta.
"""
import re
import threading
import unicodedata
from datetime import datetime

from . import indicadores, scheduler, secuencia

ARCHIVO = "ronda_completa.py"
OPCIONES_POR_DEFECTO = {"parallel": True, "batch": 0, "cycles": 1, "pause": 30.0, "preflight": True,
                        "retries": 2, "retry_pause": 5.0}
ETAPAS = ("ronda_instagram", "ronda_facebook", "envio_instagram", "envio_facebook")
ALIAS_ETAPAS = {
    "instagram": ("ronda_instagram",), "ig": ("ronda_instagram",), "ronda_instagram": ("ronda_instagram",),
    "facebook": ("ronda_facebook",), "fb": ("ronda_facebook",), "ronda_facebook": ("ronda_facebook",),
    "rondas": ("ronda_instagram", "ronda_facebook"),
    "envio": ("envio_instagram", "envio_facebook"), "envios": ("envio_instagram", "envio_facebook"),
    "mensajes": ("envio_instagram", "envio_facebook"),
    "envio_instagram": ("envio_instagram",), "envio_ig": ("envio_instagram",),
    "envio_facebook": ("envio_facebook",), "envio_fb": ("envio_facebook",),
    "todas": ETAPAS, "todo": ETAPAS,
}
DIAS = {"l": 0, "lu": 0, "lun": 0, "lunes": 0, "m": 1, "ma": 1, "mar": 1, "martes": 1, "x": 2, "mi": 2, "mie": 2,
        "miercoles": 2, "j": 3, "ju": 3, "jue": 3, "jueves": 3, "v": 4, "vi": 4, "vie": 4, "viernes": 4,
        "s": 5, "sa": 5, "sab": 5, "sabado": 5, "sabados": 5, "d": 6, "do": 6, "dom": 6, "domingo": 6, "domingos": 6}


def _plano(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return re.sub(r"\s+", " ", "".join(c for c in texto if not unicodedata.combining(c))).strip().lower()


def dias_de(valor):
    """Días de la semana (lunes = 0) a partir de lo que diga el usuario; [] = todos los días."""
    if isinstance(valor, (list, tuple)):
        if any(type(d) is not int or d not in range(7) for d in valor):
            raise ValueError("días no válidos (0 = lunes … 6 = domingo)")
        dias = set(valor)
        return [] if len(dias) == 7 else sorted(dias)
    texto = _plano(valor)
    if texto in ("", "todos", "todos los dias", "diario", "cada dia", "a diario", "siempre"):
        return []
    texto = {"entre semana": "l-v", "de lunes a viernes": "l-v", "laborables": "l-v",
             "fin de semana": "s,d", "fines de semana": "s,d", "fin de semanas": "s,d"}.get(texto, texto)
    texto = re.sub(r"\b(?:de|los)\s+", "", texto)
    texto = re.sub(r"\s+(?:a|al|hasta)\s+", "-", texto).replace(" y ", ",")
    dias = set()
    for parte in re.split(r"[,;/\s]+", texto):
        if not parte:
            continue
        try:
            if "-" in parte:
                a, b = (DIAS[x] for x in parte.split("-", 1))
                dias.update(range(a, b + 1) if a <= b else list(range(a, 7)) + list(range(0, b + 1)))
            else:
                dias.add(DIAS[parte])
        except KeyError:
            raise ValueError(f"no entiendo los días «{valor}» (usa p. ej. todos, L-V, lunes a viernes, L M X)") from None
    return [] if len(dias) == 7 else sorted(dias)


def etapas_de(valor):
    """{etapa: sí/no} a partir de «todas», «instagram, envio», una lista… Vacío = no cambia nada."""
    if not valor:
        return {}
    partes = valor if isinstance(valor, (list, tuple)) else re.split(r"[,;/]+|\s+y\s+", _plano(valor))
    elegidas = set()
    for parte in partes:
        nombre = re.sub(r"^solo_", "", _plano(parte).replace(" ", "_").replace("envio_de_mensaje", "envio"))
        if not nombre:
            continue
        if nombre not in ALIAS_ETAPAS:
            raise ValueError(f"etapa desconocida «{parte}» (usa: instagram, facebook, envio_instagram, "
                             "envio_facebook, rondas, envio o todas)")
        elegidas.update(ALIAS_ETAPAS[nombre])
    return {e: e in elegidas for e in ETAPAS}


class RondaClaude:
    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    def acciones(self):
        return {"ronda_completa": self.lanzar, "estado_ronda": self.estado, "detener_ronda": self.detener,
                "programar_ronda": self.programar, "rondas_programadas": self.programadas,
                "borrar_ronda_programada": self.borrar, "perfiles_ronda": self.perfiles,
                "guardar_perfil_ronda": self.guardar_perfil}

    # --- Ayudas ---------------------------------------------------------------------------------------------

    def _en_interfaz(self, fn, espera=60):
        hecho, salida = threading.Event(), {}

        def trabajo(_):
            try:
                salida["valor"] = fn()
            except Exception as e:  # se devuelve a Claude con su mensaje
                salida["error"] = e
            finally:
                hecho.set()
        self.app.events.put(("done", trabajo, None, None, None))
        if not hecho.wait(espera):
            raise TimeoutError("la ventana no respondió a tiempo; inténtalo de nuevo")
        if "error" in salida:
            raise salida["error"]
        return salida.get("valor")

    def _script(self):
        script = self.tab.script_file(ARCHIVO)
        if script is None or not secuencia.es_secuencia(script):
            raise RuntimeError("la ventana no tiene cargada la «Ronda completa»: pulsa ↻ en Scripts (o cierra y "
                               "vuelve a abrir Login Control)")
        return script

    def _params(self, script, perfil, instagram="", facebook="", etapas="", numero_post=0):
        params = secuencia.parametros_de_etapa(script, self.tab.store.preset(ARCHIVO), {})
        params.update(perfil=str(perfil or "").strip(), instagram=str(instagram or "").strip(),
                      facebook=str(facebook or "").strip())
        params.update(etapas_de(etapas))
        if numero_post:
            params["numero_post"] = int(numero_post)
        script.validar(params)
        return params

    def _opciones(self):
        guardadas = self.tab.store.preset(ARCHIVO).get("options", {})
        opciones = {**OPCIONES_POR_DEFECTO, **(guardadas if isinstance(guardadas, dict) else {})}
        opciones.update(cycles=1, pause=30.0)
        return opciones

    def _series(self, series):
        listos = list(self.app.ctrl.ready())
        if not series or series in (["todos"], "todos"):
            if not listos:
                raise RuntimeError("no hay teléfonos conectados y autorizados")
            return listos
        series = [series] if isinstance(series, str) else list(series)
        faltan = [s for s in series if s not in listos]
        if faltan:
            raise ValueError(f"no están conectados: {', '.join(faltan)}")
        return series

    def _plan(self, script, params):
        etapas = [e["titulo"] + (f" (se salta: {e['omitida']})" if e.get("omitida") else "")
                  for e in script.modulo.etapas(params)]
        resolver_todos = getattr(script.modulo, "resolver_todos", None)
        todos = resolver_todos(params) if resolver_todos else []
        if len(todos) <= 1:  # un perfil: la misma respuesta de siempre
            instagram, facebook, origen = script.modulo.resolver(params)
            return {"perfil": params["perfil"], "instagram": instagram or "—", "facebook": facebook or "—",
                    "sacado_de": origen, "etapas": etapas}
        # Varios perfiles (3-12-2026): uno tras otro; las mismas claves y, además, el detalle de cada perfil.
        return {"perfil": params["perfil"],
                "instagram": ", ".join(ig or "—" for _, ig, _, _ in todos),
                "facebook": ", ".join(fb or "—" for _, _, fb, _ in todos),
                "sacado_de": ", ".join(o for _, _, _, o in todos),
                "perfiles": [{"perfil": n, "instagram": ig or "—", "facebook": fb or "—", "sacado_de": o}
                             for n, ig, fb, o in todos],
                "etapas": etapas, "orden": "uno tras otro: todas las etapas de cada perfil antes del siguiente"}

    # --- Herramientas -------------------------------------------------------------------------------------

    def lanzar(self, perfil, instagram="", facebook="", etapas="", numero_post=0, series=None):
        def hacer():
            script = self._script()
            params = self._params(script, perfil, instagram, facebook, etapas, numero_post)
            serials = self._series(series)
            # origen solo se muestra en la ventana («lanzada por Claude»); la respuesta a Claude no cambia.
            run = self.tab.launch(script, serials, params, self._opciones(), origen=indicadores.POR_CLAUDE)
            return {"lanzada": True, **self._plan(script, params), "telefonos": len(serials),
                    "historial": run.historial.id if run.historial else "",
                    "nota": "Cada etapa termina en todos los teléfonos antes de la siguiente. Consulta con estado_ronda."}
        return self._en_interfaz(hacer)

    def estado(self):
        run = self.tab.run
        if run is None:
            return {"activa": False, "texto": "no se ha lanzado ninguna rutina desde que se abrió la ventana"}
        if hasattr(run, "informe"):
            return run.informe()
        cuenta = {}
        for texto in dict(run.estado).values():
            clave = "error" if str(texto).startswith("error") else str(texto)
            cuenta[clave] = cuenta.get(clave, 0) + 1
        return {"rutina": run.script.nombre, "activa": run.activa, "telefonos": len(run.serials),
                "estados": cuenta, "resumen": run.resumen}

    def detener(self):
        run = self.tab.run
        if run is None or not run.activa:
            return "no hay ninguna rutina en curso"
        self._en_interfaz(self.tab.stop)
        return "detenida: la acción en curso de cada teléfono termina y no empieza ninguna etapa más"

    def programar(self, perfil, hora, dias="todos", instagram="", facebook="", etapas="", numero_post=0, nombre=""):
        def hacer():
            script = self._script()
            params = self._params(script, perfil, instagram, facebook, etapas, numero_post)
            h, m = scheduler.parse_time(hora)
            tarea = self.tab.store.put_task({
                "nombre": str(nombre or "").strip() or f"Ronda completa · {params['perfil']}", "script": ARCHIVO,
                "params": params, "options": self._opciones(), "hora": f"{h:02d}:{m:02d}", "dias": dias_de(dias),
                "series": [], "activa": True})
            self.tab.refresh_schedule_window()
            proxima = scheduler.next_run(tarea, datetime.now())
            return {"programada": True, "id": tarea["id"], "nombre": tarea["nombre"], "hora": tarea["hora"],
                    "dias": scheduler.days_text(tarea["dias"]), "proxima": f"{proxima:%d/%m %H:%M}" if proxima else "",
                    **self._plan(script, params),
                    "nota": "Corre a su hora con la ventana de Login Control abierta, en todos los teléfonos conectados."}
        return self._en_interfaz(hacer)

    def programadas(self):
        ahora, lista = datetime.now(), []
        for t in self.tab.store.tasks():
            try:
                proxima = scheduler.next_run(t, ahora)
            except (ValueError, KeyError):
                proxima = None
            lista.append({"id": t["id"], "nombre": t.get("nombre") or t["script"], "rutina": t["script"],
                          "perfil": t.get("params", {}).get("perfil", ""), "hora": t["hora"],
                          "dias": scheduler.days_text(t.get("dias", [])), "activa": t.get("activa", True),
                          "proxima": f"{proxima:%d/%m %H:%M}" if proxima else "pausada",
                          "ultimo_resultado": t.get("resultado", "")})
        return lista

    def borrar(self, id):
        def hacer():
            tarea = next((t for t in self.tab.store.tasks() if t["id"] == id), None)
            if tarea is None:
                raise ValueError(f"no hay ninguna tarea programada con id {id}")
            self.tab.store.delete_task(id)
            self.tab.refresh_schedule_window()
            return f"borrada: {tarea.get('nombre') or tarea['script']} ({tarea['hora']})"
        return self._en_interfaz(hacer)

    def perfiles(self):
        return self._script().modulo.cargar_perfiles()

    def guardar_perfil(self, nombre, instagram="", facebook=""):
        return self._script().modulo.guardar_perfil(nombre, instagram, facebook)
