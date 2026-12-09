"""Asistente con la API de Claude: un chat que maneja los teléfonos con las herramientas de Login Control 3.0.

Bucle de herramientas manual sobre la API de mensajes. Cada herramienta pasa por el puente de la
ventana (ClaudeBridge.dispatch), así que respeta los mismos permisos y queda en el mismo registro.

3-12-2026: las herramientas salen del catálogo único (core/herramientas.py, auditoría 9), con las mismas
descripciones y respuestas que el servidor MCP, también las de la Ronda completa (auditoría 24). «Detener»
corta entre una herramienta y la siguiente, no solo al final de la respuesta.
"""
import os
import time

import anthropic

from . import herramientas

MODEL = "claude-opus-5-5"
# Precio por millón de tokens de Claude Opus 5.5, para mostrar un costo aproximado por mensaje.
PRICE = {"input": 4.00, "cache_write": 5.00, "cache_read": 0.20, "output": 20.00}
KEYRING_SERVICE, KEYRING_USER = "logincontrol", "anthropic_api_key"

SYSTEM = """Manejas teléfonos Android conectados a un PC a través de las herramientas de Login Control 3.0.
Responde en español, breve y concreto.

Cómo trabajar:
- Empieza con listar_telefonos si no sabes qué teléfonos hay. Solo los de estado "device" se pueden usar.
- Antes de tocar, mira la pantalla: captura_pantalla para ver y elementos_pantalla para ubicar botones.
  Las coordenadas x, y van en píxeles de la captura de ese teléfono, no de la pantalla real.
- En "series", una lista vacía o ["todos"] significa todos los teléfonos conectados. Con varias series,
  la acción se repite en todas, escalada a cada pantalla; la primera es la referencia de coordenadas.
- Después de actuar, comprueba el resultado con una captura antes de decir que terminaste.
- Si una herramienta devuelve un error de permiso, dile al usuario qué interruptor de la sección Claude
  (Permisos) tiene que activar; no intentes rodearlo.
- Si una herramienta dice que un teléfono está ocupado por una rutina, macro o tarea, no insistas: díselo
  al usuario.
- ronda_completa y programar_ronda hacen me gusta, repost y mensajes reales: úsalas solo cuando el usuario
  lo pida con su perfil. Sigue el avance con estado_ronda.
- Pide confirmación antes de acciones difíciles de deshacer: borrar datos, desinstalar apps, enviar
  mensajes o publicar algo."""

MAX_WAIT = 60

# Las del catálogo único y una propia del chat: «esperar».
TOOLS = [herramientas.esquema_api(h) for h in herramientas.HERRAMIENTAS] + [
    {"name": "esperar",
     "description": f"Espera unos segundos sin hacer nada, para pausas entre acciones (máximo {MAX_WAIT} s).",
     "input_schema": {"type": "object", "properties": {"segundos": {"type": "number"}}, "required": ["segundos"]}},
]

# Tareas largas juntan muchas capturas. Al llegar a TRIM_AT imágenes en el historial, se quitan las viejas y
# quedan las KEEP_IMAGES últimas: así no se llena el contexto.
TRIM_AT, KEEP_IMAGES = 12, 3

# Nombre de cada herramienta en el puente de la ventana (los argumentos se llaman igual).
BRIDGE_NAMES = {h.nombre: h.puente for h in herramientas.HERRAMIENTAS}


def load_api_key():
    """Clave de la variable de entorno o del almacén de credenciales de Windows; None si no hay."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"], "variable de entorno"
    try:
        import keyring
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    except Exception:
        key = None
    return (key, "guardada en Windows") if key else (None, "sin clave")


def save_api_key(key):
    import keyring
    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)


def delete_api_key():
    import keyring
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
    except keyring.errors.PasswordDeleteError:
        pass


def cost(usage):
    """Costo aproximado en dólares de una respuesta, con los precios de Claude Opus 5.5."""
    tokens = {
        "input": usage.input_tokens or 0,
        "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
        "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
        "output": usage.output_tokens or 0,
    }
    return sum(tokens[k] * PRICE[k] for k in PRICE) / 1_000_000


class Assistant:
    """Conversación con Claude. `run` bloquea: llámalo desde un hilo, no desde Tk."""

    def __init__(self, dispatch, on_event, client=None):
        self.dispatch = dispatch  # dispatch(herramienta_del_puente, args) -> resultado
        self.on_event = on_event  # on_event(tipo, datos) para la ventana
        self.client = client
        self.messages = []
        self.stop_requested = False
        self.total_cost = 0.0

    def set_api_key(self, key):
        # Sin clave, el SDK busca ANTHROPIC_API_KEY o un perfil de `ant auth login`.
        self.client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    def reset(self):
        self.messages = []
        self.total_cost = 0.0

    def run(self, user_text):
        self.stop_requested = False
        if self.client is None:
            self.set_api_key(None)
        self.messages.append({"role": "user", "content": user_text})
        try:
            self._loop()
        except anthropic.AuthenticationError:
            self.on_event("error", "La clave de API no es válida. Revísala en la pestaña Asistente.")
        except anthropic.PermissionDeniedError as e:
            self.on_event("error", f"La clave no tiene permiso para este modelo: {e.message}")
        except anthropic.RateLimitError:
            self.on_event("error", "Límite de uso de la API alcanzado. Espera un momento y vuelve a intentarlo.")
        except anthropic.BadRequestError as e:
            self.on_event("error", f"La API rechazó la petición: {e.message}")
        except anthropic.APIStatusError as e:
            self.on_event("error", f"Error de la API ({e.status_code}): {e.message}")
        except anthropic.APIConnectionError:
            self.on_event("error", "No hay conexión con la API de Anthropic. Revisa internet.")
        except (anthropic.AnthropicError, TypeError) as e:
            # Sin credenciales, el SDK falla al construir la petición.
            self.on_event("error", f"No se pudo usar la API: {e}")
        finally:
            self.on_event("fin", self.total_cost)

    def _trim_images(self):
        images = []
        for message in self.messages:
            if message["role"] != "user" or not isinstance(message["content"], list):
                continue
            for result in message["content"]:
                parts = result.get("content") if isinstance(result, dict) else None
                if isinstance(parts, list):
                    images += [(parts, i) for i, part in enumerate(parts) if part.get("type") == "image"]
        if len(images) < TRIM_AT:
            return
        for parts, i in images[:-KEEP_IMAGES]:
            parts[i] = {"type": "text", "text": "(captura antigua quitada para ahorrar espacio)"}

    def _wait(self, seconds):
        seconds = max(0.0, min(float(seconds), MAX_WAIT))
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self.stop_requested:
            time.sleep(0.25)
        return f"Esperé {seconds:.0f} s."

    def _loop(self):
        while True:
            self._trim_images()
            response = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM,
                tools=TOOLS,
                messages=self.messages,
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},
                # Si un filtro de seguridad rechaza la petición, la API la repite con el modelo de respaldo.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            # Se guarda la respuesta completa (con sus bloques de razonamiento) sin editarla.
            self.messages.append({"role": "assistant", "content": response.content})
            step_cost = cost(response.usage)
            self.total_cost += step_cost
            self.on_event("uso", step_cost)
            for block in response.content:
                if block.type == "text" and block.text.strip():
                    self.on_event("texto", block.text)

            if response.stop_reason == "refusal":
                self.on_event("error", "Claude no quiso hacer esta tarea.")
                return
            if response.stop_reason == "max_tokens":
                self.on_event("error", "La respuesta se cortó por largo.")
                return
            if response.stop_reason != "tool_use":
                return

            # Auditoría 24: «Detener» se mira antes de cada herramienta. Las que no se hacen igual llevan su
            # respuesta (la API la exige para cada tool_use).
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                if self.stop_requested:
                    results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                    "content": "No se hizo: el usuario pulsó Detener."})
                else:
                    results.append(self._run_tool(block))
            self.messages.append({"role": "user", "content": results})
            if self.stop_requested:
                self.on_event("error", "Detenido por el usuario.")
                return

    def _run_tool(self, block):
        args = dict(block.input) if isinstance(block.input, dict) else {}
        self.on_event("herramienta", (block.name, args))
        h = herramientas.POR_NOMBRE.get(block.name)
        try:
            if block.name == "esperar":
                return {"type": "tool_result", "tool_use_id": block.id, "content": self._wait(args.get("segundos", 5))}
            if h is None:
                raise ValueError(f"herramienta desconocida: {block.name}")
            result = self.dispatch(h.puente, herramientas.argumentos(h, args))
        except Exception as e:
            return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                    "content": f"{type(e).__name__}: {e}"}
        # Las mismas respuestas que da el servidor MCP.
        if h.respuesta == "imagen":
            content = [{"type": "text", "text": herramientas.texto_captura(args.get("serie"), result)},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                    "data": result["png_base64"]}}]
        elif h.respuesta == "directa" and isinstance(result, str):
            content = result
        else:
            content = herramientas.como_texto(result)
        return {"type": "tool_result", "tool_use_id": block.id, "content": content}
