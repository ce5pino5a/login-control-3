"""Puente entre el servidor MCP (Claude) y la ventana: HTTP solo en 127.0.0.1 y con token.

El análisis de Panda encontró su API abierta a toda la red (0.0.0.0:22222) y sin contraseña.
Aquí solo responde al propio PC y cada petición debe traer el token guardado en ~/.logincontrol.
"""
import base64
import hmac
import io
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import herramientas
from .config import STATE_DIR
from .ocupacion import nota as ocupacion_nota
from .controller import SHOT_MAX

# Los permisos de cada herramienta salen del catálogo único (core/herramientas.py, auditoría 9).
ADMIN_TOOLS = herramientas.puentes(permiso="admin")  # {"shell", "instalar_apk", "enviar_archivo"}
RUTINAS_TOOLS = herramientas.puentes(permiso="rutinas")  # auditoría 21: lanzar, programar o cambiar rutinas
ESPERA_ENTREGA = 120  # auditoría 20: segundos como mucho que Claude espera a que lleguen sus toques


class _Server(ThreadingHTTPServer):
    # En Windows, SO_REUSEADDR deja que dos procesos abran el mismo puerto; aquí no se quiere.
    allow_reuse_address = False
    daemon_threads = True


def _short(args):
    text = json.dumps(args, ensure_ascii=False)
    return text if len(text) <= 160 else text[:157] + "…"


class ClaudeBridge:
    def __init__(self, ctrl, port, permissions, on_event, actions, ocupacion=None, notice=None):
        self.ctrl, self.port = ctrl, port
        self.permissions = permissions  # dict {"control", "admin", "rutinas"} que cambia la ventana
        self.on_event = on_event
        self.actions = actions
        # Auditoría 19: teléfonos que maneja una rutina, macro o tarea (core/ocupacion.py); None = no se mira.
        self.ocupacion = ocupacion
        self.notice = notice or (lambda text: None)  # aviso al Registro de la ventana
        self.token = secrets.token_urlsafe(24)
        self.server = None
        self.state_file = os.path.join(STATE_DIR, "bridge.json")

    def start(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/call" or not hmac.compare_digest(self.headers.get("X-Token", ""), bridge.token):
                    return self.reply(403, {"ok": False, "error": "token inválido"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                    result = bridge.dispatch(body.get("tool", ""), body.get("args") or {})
                    self.reply(200, {"ok": True, "result": result})
                except Exception as e:
                    self.reply(200, {"ok": False, "error": f"{type(e).__name__}: {e}"})

            def reply(self, code, data):
                raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        error = None
        for port in range(self.port, self.port + 10):
            try:
                self.server = _Server(("127.0.0.1", port), Handler)
                break
            except OSError as e:
                error = e
        else:
            raise error
        self.port = self.server.server_address[1]
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump({"port": self.port, "token": self.token, "pid": os.getpid()}, f)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server = None
            try:
                os.remove(self.state_file)
            except OSError:
                pass

    def dispatch(self, tool, args):
        handler = getattr(self, "t_" + tool, None)
        if handler is None:
            raise ValueError(f"herramienta desconocida: {tool}")
        if not self.permissions["control"]:
            raise PermissionError("el control de Claude está desactivado en la ventana (pestaña Claude)")
        if tool in ADMIN_TOOLS and not self.permissions["admin"]:
            raise PermissionError("hay que marcar 'instalar APK, enviar archivos y comandos shell' "
                                  "en la pestaña Claude de la ventana")
        if tool in RUTINAS_TOOLS and not self.permissions.get("rutinas", False):
            raise PermissionError("hay que marcar 'Permitir que Claude lance y programe rutinas' "
                                  "en la sección Claude de la ventana (Permisos)")
        self.on_event(f"{tool} {_short(args)}")
        return handler(**args)

    # Ayudas

    def _serials(self, series):
        ready = self.ctrl.ready()
        if isinstance(series, str):
            series = [series]
        if not series or series == ["todos"]:
            if not ready:
                raise RuntimeError("no hay teléfonos conectados y autorizados")
            return ready
        missing = [s for s in series if s not in ready]
        if missing:
            raise ValueError(f"no están conectados: {', '.join(missing)}. "
                             f"Conectados: {', '.join(ready) or 'ninguno'}")
        return list(series)

    def _libres(self, serials, accion):
        """Auditoría 19: quita los teléfonos que maneja una rutina, una macro o una tarea. Devuelve (libres, ocupados);
        si no queda ninguno libre, error. El aviso va también al Registro."""
        ocupados = self.ocupacion.ocupados(serials) if self.ocupacion is not None else {}
        if not ocupados:
            return serials, {}
        libres = [s for s in serials if s not in ocupados]
        texto = ocupacion_nota(ocupados, self.ctrl.display_name)
        self.notice(f"Aviso: Claude pidió {accion}; no se hizo en {texto}.")
        if not libres:
            raise RuntimeError(f"no se hizo: {'ese teléfono está ocupado' if len(serials) == 1 else 'todos están ocupados'}"
                               f" — {texto}. Espera a que termine o pide al usuario que lo detenga.")
        return libres, ocupados

    def _con_ocupados(self, texto, ocupados):
        """El texto de siempre y, solo si hubo teléfonos ocupados, en cuáles no se hizo."""
        if not ocupados:
            return texto
        return f"{texto}. No se hizo en {ocupacion_nota(ocupados, self.ctrl.display_name)}"

    def _scale(self, serial):
        """Factor entre los píxeles reales y los de las capturas que ve Claude."""
        w, h = self.ctrl.ref_size(serial)
        return min(1.0, SHOT_MAX / max(w, h))

    # Herramientas (los nombres coinciden con mcp_server.py)

    def t_dispositivos(self):
        streams = self.ctrl.streams
        return [{"serie": d.serial, "nombre": self.ctrl.display_name(d.serial), "modelo": d.model, "conexion": d.transport, "estado": d.state,
                 "pantalla_visible": streams.running(d.serial)} for d in self.ctrl.devices.values()]

    def t_captura(self, serie):
        [serial] = self._serials([serie])
        img, _ = self.ctrl.screenshot(serial, SHOT_MAX)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        real_w, real_h = self.ctrl.last_size[serial]
        return {"png_base64": base64.b64encode(buf.getvalue()).decode(), "ancho": img.width,
                "alto": img.height, "ancho_real": real_w, "alto_real": real_h}

    def t_elementos(self, serie):
        [serial] = self._serials([serie])
        items = self.ctrl.elements(serial)
        k = self._scale(serial)
        for item in items:
            item["centro"] = [round(v * k) for v in item["centro"]]
            item["limites"] = [round(v * k) for v in item["limites"]]
        return items

    # Toques, teclas y texto: la respuesta sale cuando ya llegaron (auditoría 20) y no se hacen en los teléfonos que
    # maneja una rutina, macro o tarea (auditoría 19). La referencia de coordenadas sigue siendo la primera serie.

    def t_tocar(self, series, x, y):
        serials = self._serials(series)
        libres, ocupados = self._libres(serials, f"tocar ({x}, {y})")
        k = self._scale(serials[0])
        self.ctrl.tap(serials[0], libres, x / k, y / k, esperar=ESPERA_ENTREGA)
        return self._con_ocupados(f"toque en ({x}, {y}) en {len(libres)} teléfono(s)", ocupados)

    def t_deslizar(self, series, x1, y1, x2, y2, ms=300):
        serials = self._serials(series)
        libres, ocupados = self._libres(serials, "deslizar")
        k = self._scale(serials[0])
        self.ctrl.swipe(serials[0], libres, x1 / k, y1 / k, x2 / k, y2 / k, ms, esperar=ESPERA_ENTREGA)
        return self._con_ocupados(f"deslizado de ({x1}, {y1}) a ({x2}, {y2}) en {len(libres)} teléfono(s)", ocupados)

    def t_mantener(self, series, x, y, ms=800):
        serials = self._serials(series)
        libres, ocupados = self._libres(serials, f"una pulsación larga en ({x}, {y})")
        k = self._scale(serials[0])
        self.ctrl.swipe(serials[0], libres, x / k, y / k, x / k, y / k, ms, esperar=ESPERA_ENTREGA)
        return self._con_ocupados(f"pulsación larga en ({x}, {y}) en {len(libres)} teléfono(s)", ocupados)

    def t_tecla(self, series, tecla):
        serials = self._serials(series)
        libres, ocupados = self._libres(serials, f"la tecla {tecla}")
        self.ctrl.key(libres, tecla, esperar=ESPERA_ENTREGA)
        return self._con_ocupados(f"tecla {tecla} en {len(libres)} teléfono(s)", ocupados)

    def _por_telefono(self, resultado, ocupados):
        for s, quien in ocupados.items():
            resultado[s] = f"no se hizo: lo usa {quien}"
        return resultado

    def t_escribir(self, series, texto):
        libres, ocupados = self._libres(self._serials(series), "escribir texto")
        return self._por_telefono(self.ctrl.text(libres, texto, esperar=ESPERA_ENTREGA), ocupados)

    def t_abrir_app(self, series, paquete):
        libres, ocupados = self._libres(self._serials(series), f"abrir {paquete}")
        return self._por_telefono(self.ctrl.open_app(libres, paquete), ocupados)

    def t_apps(self, serie, filtro=""):
        [serial] = self._serials([serie])
        return self.ctrl.packages(serial, filtro)

    def t_espejar(self, series):
        return self.actions["espejar"](self._serials(series))

    def t_shell(self, series, comando):
        return self.ctrl.shell(self._serials(series), comando)

    def t_instalar_apk(self, series, ruta):
        if not os.path.isfile(ruta):
            raise FileNotFoundError(ruta)
        return self.ctrl.install(self._serials(series), ruta)

    def t_enviar_archivo(self, series, ruta, destino="/sdcard/Download/"):
        if not os.path.exists(ruta):
            raise FileNotFoundError(ruta)
        return self.ctrl.push(self._serials(series), ruta, destino)

    # Rutinas de la pestaña Scripts (3-12-2026): la «Ronda completa» por etapas (core/ronda_claude.py).

    def _rutina(self, herramienta, /, **args):  # «/»: programar_ronda y guardar_perfil_ronda tienen «nombre»
        accion = self.actions.get(herramienta)
        if accion is None:
            raise RuntimeError("esta ventana no ofrece rutinas a Claude; ciérrala y vuelve a abrirla")
        return accion(**args)

    def t_ronda_completa(self, perfil, instagram="", facebook="", etapas="", numero_post=0, series=None):
        return self._rutina("ronda_completa", perfil=perfil, instagram=instagram, facebook=facebook,
                            etapas=etapas, numero_post=numero_post, series=series)

    def t_estado_ronda(self):
        return self._rutina("estado_ronda")

    def t_detener_ronda(self):
        return self._rutina("detener_ronda")

    def t_programar_ronda(self, perfil, hora, dias="todos", instagram="", facebook="", etapas="", numero_post=0,
                          nombre=""):
        return self._rutina("programar_ronda", perfil=perfil, hora=hora, dias=dias, instagram=instagram,
                            facebook=facebook, etapas=etapas, numero_post=numero_post, nombre=nombre)

    def t_rondas_programadas(self):
        return self._rutina("rondas_programadas")

    def t_borrar_ronda_programada(self, id):
        return self._rutina("borrar_ronda_programada", id=id)

    def t_perfiles_ronda(self):
        return self._rutina("perfiles_ronda")

    def t_guardar_perfil_ronda(self, nombre, instagram="", facebook=""):
        return self._rutina("guardar_perfil_ronda", nombre=nombre, instagram=instagram, facebook=facebook)
