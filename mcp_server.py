"""Servidor MCP: deja que Claude maneje los teléfonos a través de la ventana de Login Control 3.0.

La ventana (python app.py) tiene que estar abierta: este servidor solo reenvía cada herramienta
a su API local. Para registrarlo en Claude Code:
    claude mcp add logincontrol -- python <ruta>/mcp_server.py

3-12-2026 (auditoría 9): las herramientas salen del catálogo único `core/herramientas.py`, el mismo del chat de
la ventana. El servidor de `Downloads\\controlbot` solo lanza este archivo.
"""
import base64
import importlib.util
import inspect
import json
import os
import sys
import urllib.error
import urllib.request

# ToolError es la única excepción cuyo mensaje llega a Claude; las demás se ocultan.
try:  # mcp 2.x
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer, Image
    from mcp.server.fastmcp.exceptions import ToolError

STATE_FILE = os.path.join(os.path.expanduser("~"), ".logincontrol", "bridge.json")


def _cargar_catalogo():
    # Por su ruta y con otro nombre: el lanzador de controlbot tiene su propia carpeta `core`.
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core", "herramientas.py")
    spec = importlib.util.spec_from_file_location("logincontrol_herramientas", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses lo busca aquí
    spec.loader.exec_module(modulo)
    return modulo


catalogo = _cargar_catalogo()
mcp = MCPServer("logincontrol", instructions=catalogo.INSTRUCCIONES)


def call(tool, **args):
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            info = json.load(f)
    except FileNotFoundError:
        raise ToolError("La ventana de Login Control 3.0 no está abierta. Ábrela con: python app.py")
    req = urllib.request.Request(
        f"http://127.0.0.1:{info['port']}/call",
        data=json.dumps({"tool": tool, "args": args}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": info["token"]})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        data = json.load(e)
    except urllib.error.URLError:
        raise ToolError("La ventana de Login Control 3.0 no responde. ¿Se cerró? Ábrela de nuevo.")
    if not data.get("ok"):
        raise ToolError(data.get("error", "error desconocido"))
    return data["result"]


def as_text(result):
    return catalogo.como_texto(result)


# Tipos de Python de cada parámetro: de ellos sale el esquema que ve Claude (el mismo de las funciones de antes).
_TIPOS = {"texto": str, "serie": str, "entero": int, "series": list[str], "series_opcional": list[str] | None}


def _funcion(h):
    """Una función con la firma de la herramienta (nombres, tipos y valores por defecto del catálogo)."""
    firma = inspect.Signature(
        [inspect.Parameter(p.nombre, inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=_TIPOS[p.tipo],
                           default=inspect.Parameter.empty if p.obligatorio else p.defecto) for p in h.parametros],
        return_annotation=inspect.Signature.empty if h.respuesta == "imagen" else str)

    def herramienta(*args, **kwargs):
        ligados = firma.bind(*args, **kwargs)
        ligados.apply_defaults()
        resultado = call(h.puente, **catalogo.argumentos(h, ligados.arguments))
        if h.respuesta == "imagen":
            serie = ligados.arguments["serie"]
            return [catalogo.texto_captura(serie, resultado),
                    Image(data=base64.b64decode(resultado["png_base64"]), format="png")]
        return resultado if h.respuesta == "directa" else as_text(resultado)

    herramienta.__name__ = herramienta.__qualname__ = h.nombre
    herramienta.__doc__ = h.descripcion
    herramienta.__signature__ = firma
    herramienta.__annotations__ = {p.nombre: _TIPOS[p.tipo] for p in h.parametros}
    if h.respuesta != "imagen":
        herramienta.__annotations__["return"] = str
    return herramienta


for _h in catalogo.HERRAMIENTAS:
    globals()[_h.nombre] = mcp.tool(name=_h.nombre, description=_h.descripcion)(_funcion(_h))


if __name__ == "__main__":
    mcp.run()
