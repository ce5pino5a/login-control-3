"""Rutinas por etapas (3-12-2026): varios scripts, uno detrás de otro, en los mismos teléfonos.

Un script de secuencia es un .py de scripts/ con SECUENCIA = True y una función etapas(p) que devuelve, en orden,
una lista de etapas (dicts):

    {"titulo": "Ronda Instagram", "script": "ronda_instagram.py", "params": {"cuentas": ["neofitafer"]},
     "paquete": "com.instagram.android", "todos_a_la_vez": False}
    {"titulo": "Ronda Facebook", "omitida": "sin perfil de Facebook"}      # se anota y se salta

Cada etapa es una Ejecucion normal (con su historial, sus reintentos y sus tandas). Sus parámetros salen de los
valores por defecto del script, encima la configuración guardada con «Guardar configuración» y encima lo que la
etapa cambia (normalmente el perfil). La siguiente etapa empieza cuando la anterior terminó en todos sus teléfonos.
Los teléfonos que no tienen la app de la etapa se saltan esa etapa. «todos_a_la_vez» fuerza todos los teléfonos a
la vez y sin tandas (lo necesita «Envío de mensaje»: sus teléfonos se esperan entre sí). Detener corta la etapa en
curso y no empieza las demás.

Para la ventana, una Secuencia se comporta como una Ejecucion (mismos atributos que lee ui_scripts.py); sus
«ciclos» son las etapas.
"""
import copy
import re
import threading
import time
from datetime import datetime

from .motor import Ejecucion, validar_reintentos, validar_tanda
from .script_store import RunHistory

PAUSA_ENTRE_ETAPAS = 5  # segundos
# 4-12-2026: los scripts dicen «… no tiene una sesión abierta en este teléfono» cuando la app está instalada pero sin
# cuenta. En una rutina por etapas ese teléfono no cuenta como error y se salta las demás etapas de la misma app.
SIN_SESION = re.compile(r"no tiene una sesión abierta", re.IGNORECASE)


def es_secuencia(script):
    modulo = getattr(script, "modulo", None)
    return bool(getattr(modulo, "SECUENCIA", False)) and callable(getattr(modulo, "etapas", None))


class Etapa:
    def __init__(self, titulo, script=None, params=None, paquete="", todos_a_la_vez=False, omitida=""):
        self.titulo, self.script, self.params = titulo, script, params or {}
        self.paquete, self.todos_a_la_vez, self.omitida = paquete, bool(todos_a_la_vez), omitida


def parametros_de_etapa(script, preset, cambios):
    """Valores por defecto del script ← configuración guardada ← cambios de la etapa."""
    params = copy.deepcopy(script.parametros)
    guardados = (preset or {}).get("params", {})
    if isinstance(guardados, dict):
        for clave in params:
            if clave in guardados:
                params[clave] = copy.deepcopy(guardados[clave])
    params.update(copy.deepcopy(cambios or {}))
    return params


class Secuencia:
    es_secuencia = True

    def __init__(self, ctrl, cfg, script, serials, params, opciones=None, obtener_script=None,
                 preset=lambda archivo: {}, on_event=None, historial=True, pausa_etapas=PAUSA_ENTRE_ETAPAS):
        self.ctrl, self.cfg, self.script = ctrl, cfg, script
        self.serials = list(serials)
        if not self.serials or len(set(self.serials)) != len(self.serials):
            raise ValueError("elige teléfonos sin duplicados")
        self.params = copy.deepcopy(params)
        script.validar(self.params)
        opciones = dict(opciones or {})
        if opciones.get("cycles", 1) != 1:
            # Repetir por ciclos volvería a enviar los mensajes: para repetirla, se programa en Horarios.
            raise ValueError("una rutina por etapas se hace una vez por ejecución; elige «Una vez» y, para "
                             "repetirla, prográmala en Horarios")
        self.paralelo = bool(opciones.get("parallel", True))
        self.por_tanda = validar_tanda(opciones.get("batch", 0))
        self.validar = bool(opciones.get("preflight", True))
        self.reintentos, self.pausa_reintentos = validar_reintentos(opciones.get("retries", 2),
                                                                    opciones.get("retry_pause", 5))
        self.opciones = {"parallel": self.paralelo, "batch": self.por_tanda, "cycles": 1, "pause": 0,
                         "preflight": self.validar, "retries": self.reintentos, "retry_pause": self.pausa_reintentos}
        self.pausa_ciclos, self.pausa_etapas = 0, pausa_etapas
        self.on_event = on_event or (lambda kind, data: None)
        self.etapas = self._preparar(obtener_script, preset)
        if not self.etapas:
            raise ValueError("la rutina no tiene ninguna etapa que hacer")
        self.ciclos = len(self.etapas)  # la barra de avance de la ventana cuenta etapas × teléfonos
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.thread = None
        self.actual = None   # Ejecucion de la etapa en curso
        self.numero = 0      # etapa en curso (1..n)
        self.resultados = []
        self.resumen = ""
        self._estado_propio = {}
        self._sin_sesion = {}  # paquete → teléfonos con la app sin sesión (se saltan sus demás etapas)
        self._hechas = {s: 0 for s in self.serials}
        self.historial = None
        if historial:
            self.historial = RunHistory(cfg["script_history_dir"], {
                "script": script.archivo, "nombre": script.nombre, "series": self.serials, "params": self.params,
                "options": self.opciones, "etapas": [e.titulo for e in self.etapas], "fallidos": []})

    def _preparar(self, obtener_script, preset):
        etapas = []
        for crudo in self.script.modulo.etapas(copy.deepcopy(self.params)):
            titulo = crudo.get("titulo") or crudo.get("script", "etapa")
            if crudo.get("omitida"):
                etapas.append(Etapa(titulo, omitida=str(crudo["omitida"])))
                continue
            script = obtener_script(crudo["script"]) if obtener_script else None
            if script is None:
                raise ValueError(f"no está cargada la rutina {crudo['script']} de la etapa «{titulo}»; "
                                 "pulsa ↻ en Scripts")
            params = parametros_de_etapa(script, preset(script.archivo), crudo.get("params"))
            try:
                script.validar(params)
            except (ValueError, TypeError) as e:
                raise ValueError(f"etapa «{titulo}»: {e}") from e
            etapas.append(Etapa(titulo, script, params, crudo.get("paquete") or getattr(script, "paquete", ""),
                                crudo.get("todos_a_la_vez", False)))
        return etapas

    # --- Lo que la ventana lee de una ejecución -------------------------------------------------------------

    @property
    def fallidos(self):
        return []  # una ronda por etapas no se reintenta entera: cada etapa ya tiene sus reintentos

    @property
    def activa(self):
        return self.thread is not None and self.thread.is_alive()

    @property
    def ciclo(self):
        return self.numero

    @property
    def estado(self):
        with self.lock:
            estado = dict(self._estado_propio)
            if self.actual is not None:
                estado.update(self.actual.estado)
            return estado

    @property
    def avances(self):
        return dict(self.actual.avances) if self.actual is not None else {}

    @property
    def intentos(self):
        return dict(self.actual.intentos) if self.actual is not None else {}

    @property
    def completados(self):
        with self.lock:
            actual = self.actual.completados if self.actual is not None else {}
            return {s: self._hechas[s] + actual.get(s, 0) for s in self.serials}

    def start(self):
        self.thread = threading.Thread(target=self._todo, daemon=True)
        self.thread.start()
        return self

    def detener(self):
        self.stop.set()
        with self.lock:
            actual = self.actual
        if actual is not None:
            actual.detener()

    def informe(self):
        """Resumen para Claude: etapa en curso, cómo van sus teléfonos y cómo acabaron las anteriores."""
        etapa = self.etapas[self.numero - 1] if self.numero else None
        cuenta = {}
        for texto in self.estado.values():
            clave = "error" if str(texto).startswith("error") else str(texto)
            cuenta[clave] = cuenta.get(clave, 0) + 1
        return {"rutina": self.script.nombre, "activa": self.activa, "perfil": self.params.get("perfil", ""),
                "etapa_en_curso": f"{self.numero}/{len(self.etapas)} {etapa.titulo}" if etapa and self.activa else "",
                "telefonos": len(self.serials), "estados_de_la_etapa": cuenta,
                "etapas": [{"etapa": e.titulo, **next((r for r in self.resultados if r["etapa"] == e.titulo), {})}
                           for e in self.etapas],
                "resumen": self.resumen, "historial": self.historial.id if self.historial else ""}

    # --- Ejecución ----------------------------------------------------------------------------------------

    def emit(self, kind, data):
        if self.historial:
            try:
                self.historial.record(kind, data)
            except OSError:
                pass
        self.on_event(kind, data)

    def _de_etapa(self, kind, data):
        """Eventos de la Ejecucion de una etapa: su historial ya los guarda; aquí solo van a la ventana."""
        if kind in ("fin", "ciclo"):
            return  # el fin y los ciclos de la ronda los marca la Secuencia
        if kind == "progreso":
            data = {**data, "ciclo": self.numero}
        self.on_event(kind, data)

    def _marcar(self, serial, texto):
        with self.lock:
            self._estado_propio[serial] = texto
        self.on_event("estado", (serial, texto))

    def _con_app(self, etapa):
        """(teléfonos con la app de la etapa, sin ella). Si no se puede comprobar, el teléfono entra y su
        validación decide."""
        if not etapa.paquete:
            return list(self.serials), []
        tiene = {}

        def mirar(serial):
            try:
                salida = self.ctrl.adb.shell(serial, f"pm list packages {etapa.paquete}", timeout=15)
                tiene[serial] = f"package:{etapa.paquete}" in str(salida).splitlines()
            except Exception:
                tiene[serial] = True
        hilos = [threading.Thread(target=mirar, args=(s,), daemon=True) for s in self.serials]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(30)
        return ([s for s in self.serials if tiene.get(s, True)], [s for s in self.serials if not tiene.get(s, True)])

    def _anotar(self, etapa, resultado, **extra):
        self.resultados.append({"etapa": etapa.titulo, "resultado": resultado, **extra})
        if self.historial:
            try:
                self.historial.save(resultados=self.resultados)
            except OSError:
                pass

    def _todo(self):
        inicio = time.monotonic()
        total = len(self.etapas)
        self.emit("log", f"«{self.script.nombre}» en {len(self.serials)} teléfono(s), por etapas: "
                         + " → ".join(e.titulo for e in self.etapas) + ".")
        error = ""
        try:
            for numero, etapa in enumerate(self.etapas, 1):
                if self.stop.is_set():
                    self._anotar(etapa, "no empezó (detenida)")
                    continue
                self.numero = numero
                self.emit("ciclo", {"actual": numero, "total": total, "pausa": False})
                if etapa.omitida:
                    self._anotar(etapa, "omitida", motivo=etapa.omitida)
                    self.emit("log", f"Etapa {numero}/{total} «{etapa.titulo}»: se salta ({etapa.omitida}).")
                    continue
                telefonos, sin_app = self._con_app(etapa)
                ya_sin_sesion = [s for s in telefonos if s in self._sin_sesion.get(etapa.paquete, ())]
                telefonos = [s for s in telefonos if s not in ya_sin_sesion]
                with self.lock:
                    for serial in telefonos:
                        self._estado_propio.pop(serial, None)
                for serial in sin_app:
                    self._marcar(serial, f"sin la app de «{etapa.titulo}»: se salta")
                for serial in ya_sin_sesion:
                    self._marcar(serial, f"sin sesión en la app de «{etapa.titulo}»: se salta")
                if not telefonos:
                    motivo = "ningún teléfono tiene la app con sesión" if ya_sin_sesion else "ningún teléfono tiene la app"
                    self._anotar(etapa, "omitida", motivo=motivo)
                    self.emit("log", f"Etapa {numero}/{total} «{etapa.titulo}»: {motivo}; se salta.")
                    continue
                aparte = f" ({len(sin_app)} sin la app se la saltan)" if sin_app else ""
                if ya_sin_sesion:
                    aparte += f" ({len(ya_sin_sesion)} sin sesión se la saltan)"
                self.emit("log", f"Etapa {numero}/{total}: «{etapa.titulo}» en {len(telefonos)} teléfono(s){aparte}.")
                juntos = etapa.todos_a_la_vez
                run = Ejecucion(self.ctrl, self.cfg, etapa.script, telefonos, etapa.params,
                                paralelo=True if juntos else self.paralelo, on_event=self._de_etapa,
                                ciclos=1, pausa_ciclos=0, validar=self.validar, reintentos=self.reintentos,
                                pausa_reintentos=self.pausa_reintentos, por_tanda=0 if juntos else self.por_tanda)
                with self.lock:
                    self.actual = run
                if self.stop.is_set():
                    run.detener()
                run.start()
                run.thread.join()
                with self.lock:
                    for serial, n in run.completados.items():
                        self._hechas[serial] += n
                    for serial, texto in run.estado.items():
                        self._estado_propio[serial] = f"«{etapa.titulo}»: {texto}"
                    self.actual = None
                errores = getattr(run, "errores", None) or {}
                nuevos_sin_sesion = [s for s in run.fallidos if SIN_SESION.search(str(errores.get(s, "")))]
                if etapa.paquete:
                    self._sin_sesion.setdefault(etapa.paquete, set()).update(nuevos_sin_sesion)
                extra = {"sin_sesion": len(nuevos_sin_sesion) + len(ya_sin_sesion)} \
                    if nuevos_sin_sesion or ya_sin_sesion else {}
                self._anotar(etapa, run.resumen, telefonos=len(telefonos), sin_app=len(sin_app),
                             con_error=len([s for s in run.fallidos if s not in nuevos_sin_sesion]),
                             historial=run.historial.id if run.historial else "", **extra)
                if numero < total and not self.stop.is_set():
                    self.stop.wait(self.pausa_etapas)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            self.emit("log", f"La rutina por etapas se cortó: {error}")
        finally:
            hechas = sum(1 for r in self.resultados if r["resultado"] not in ("omitida", "no empezó (detenida)"))
            con_error = error or any(r.get("con_error") for r in self.resultados)
            estado = "detenida" if self.stop.is_set() else ("con errores" if con_error else "terminada")
            self.resumen = (f"{self.script.nombre}: {estado} · {hechas} de {total} etapas hechas"
                            f" · {time.monotonic() - inicio:.0f} s")
            if self.historial:
                try:
                    self.historial.save(estado=estado, resultados=self.resultados, resumen=self.resumen,
                                        fin=datetime.now().astimezone().isoformat(timespec="seconds"))
                except OSError:
                    pass
            self.emit("log", self.resumen)
            self.emit("fin", self.resumen)
