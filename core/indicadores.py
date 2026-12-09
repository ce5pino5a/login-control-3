"""Textos de los indicadores de la ventana (3-12-2026, auditoría 11, 12 y 14), sin widgets:
qué está en curso, quién lanzó la rutina y a cuántos teléfonos va cada botón.

app.py y core/ui_scripts.py solo los muestran; las acciones y las paradas son las mismas de siempre.
"""
from datetime import datetime

# Quién lanzó una rutina de Scripts (ScriptsTab.launch): se muestra como «lanzada por …».
POR_TI, POR_CLAUDE = "ti", "Claude"


def plural(n, uno, varios=None):
    return f"{n} {uno if n == 1 else (varios or uno + 's')}"


def recortar(texto, largo):
    texto = " ".join(str(texto).splitlines()).strip()
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + "…"


def hace(segundos):
    s = max(0, int(segundos))
    if s < 60:
        return f"hace {s} s"
    if s < 3600:
        return f"hace {s // 60} min"
    if s < 86400:
        return f"hace {s // 3600} h"
    return f"hace {s // 86400} d"


def por_horario(nombre):
    return f"el horario «{nombre}»"


# --- 14. A cuántos teléfonos va un botón ----------------------------------------------------------------------

def destino(seleccionados, conectados):
    """Botones que usan «los seleccionados o, sin selección, todos los conectados» (App.targets)."""
    if seleccionados:
        return plural(seleccionados, "seleccionado")
    if conectados:
        return f"todos ({conectados})"
    return "ningún teléfono"


def pista_destino(seleccionados, conectados):
    if seleccionados:
        return f"Los botones actúan sobre {plural(seleccionados, 'teléfono seleccionado', 'teléfonos seleccionados')}."
    return (f"Sin selección, los botones actúan sobre todos los conectados ({conectados}), salvo los de Wi-Fi, "
            "que necesitan una selección.")


# --- 11 y 12. Qué está en curso y quién lo lanzó -------------------------------------------------------------

def avance(run):
    """«Etapa 2/4 · 45 %» o «Ciclo 3/∞» de una Ejecucion (motor) o una Secuencia (por etapas).
    El % es el mismo cálculo que la barra de la pestaña Scripts."""
    vuelta = "Etapa" if getattr(run, "es_secuencia", False) else "Ciclo"
    total = run.ciclos
    texto = f"{vuelta} {max(run.ciclo, 1)}/{total or '∞'}"
    if total and run.serials:
        hechos = sum(run.completados.values())
        texto += f" · {min(100, int(hechos / (total * len(run.serials)) * 100))} %"
    return texto


def en_curso(rutina=None, origen="", validando=False, macros=0, tareas=(), claude=None, ahora=None):
    """Indicador de la cabecera: (línea de lo que corre, línea de la última orden de Claude, ¿hay algo que parar?).

    rutina: la ejecución activa de Scripts (o None) · origen: quién la lanzó · validando: «Validar ahora» en curso
    macros: cuántas macros se reproducen · tareas: nombres de las tareas programadas de Macros en curso
    claude: (datetime, texto) de la última orden que pasó por el puente, o None.
    """
    partes = []
    if rutina is not None:
        texto = f"{rutina.script.nombre} · {avance(rutina)}"
        if origen:
            texto += f" · por {origen}"
        parada = getattr(rutina, "stop", None)
        if parada is not None and parada.is_set():
            texto += " · deteniendo…"
        partes.append(texto)
    elif validando:
        partes.append("Validando teléfonos…")
    if macros:
        partes.append(f"{plural(macros, 'macro')} en curso")
    tareas = list(tareas)
    if len(tareas) == 1:
        partes.append(f"Tarea «{tareas[0]}»")
    elif tareas:
        partes.append(f"{len(tareas)} tareas programadas en curso")
    principal = "▶  " + "  ·  ".join(partes) if partes else "Nada en curso"
    linea_claude = ""
    if claude:
        cuando, texto = claude
        linea_claude = f"Última orden de Claude, {hace(((ahora or datetime.now()) - cuando).total_seconds())}: " \
                       f"{recortar(texto, 70)}"
    return recortar(principal, 120), linea_claude, rutina is not None or bool(macros) or bool(tareas)


def aviso_scripts(nombre, origen, inicio, activa, fin=None, otra_elegida=False):
    """Aviso de la pestaña Scripts: quién lanzó la rutina que corre (o la última) y cuándo. El nombre solo se
    escribe si arriba está elegida otra rutina (el caso del 3-12: Claude lanzó la Ronda completa con «Etapa dos»
    elegida); si es la misma, el aviso cabe en una línea."""
    if activa:
        if otra_elegida:
            return f"▶ En curso: «{nombre}» · lanzada por {origen} a las {inicio:%H:%M} (arriba está elegida otra)"
        return f"▶ En curso · lanzada por {origen} a las {inicio:%H:%M}"
    cuando = f"{inicio:%H:%M}–{fin:%H:%M}" if fin else f"desde las {inicio:%H:%M}"
    return f"Última ejecución{f': «{nombre}»' if otra_elegida else ''} · lanzada por {origen} · {cuando}"
