"""Ventana «Programar rutina» (9-12-2026): la lógica sin widgets, para probarla sola.

- qué script corre (lista desplegable con todos los scripts);
- cómo se reparte en los teléfonos: todos a la vez, en tandas de N o uno a la vez;
- el perfil, escrito en el parámetro que usa cada script.

No cambia lo que se guarda: las tareas siguen con «script», «params» y «options» como siempre
(options.parallel / options.batch, igual que la pestaña Scripts).
"""
import copy

TODOS = "Todos a la vez"
TANDAS = "En tandas de"
UNO = "Uno a la vez"
MODOS = (TODOS, TANDAS, UNO)
TANDA_POR_DEFECTO = 10

# 9-12-2026: perfiles que salen para elegir en «Perfil» (Programar rutina y pestaña Scripts). Se puede escribir
# cualquier otro a mano. Cambiar la lista aquí la cambia en los dos sitios.
PERFILES_PREDETERMINADOS = ("santiagoealcala", "neofitafer", "warrieta.gomez", "loginproject")

# Parámetro del perfil, en orden de preferencia: «perfil» (Ronda completa, Envío de mensaje) o «cuentas»
# (Ronda Instagram y Ronda Facebook, una lista).
CAMPOS_PERFIL = ("perfil", "cuentas")


def modo_de(options):
    """(modo, tamaño de tanda) de unas options guardadas."""
    options = options if isinstance(options, dict) else {}
    try:
        batch = int(options.get("batch", 0) or 0)
    except (TypeError, ValueError):
        batch = 0
    if batch > 0:
        return TANDAS, batch
    if options.get("parallel") is True:
        return TODOS, TANDA_POR_DEFECTO
    return UNO, TANDA_POR_DEFECTO


def con_modo(options, modo, tanda=TANDA_POR_DEFECTO):
    """Copia de options con el modo elegido; el resto (ciclos, reintentos…) queda igual."""
    from . import motor
    if modo not in MODOS:
        raise ValueError("Elige cómo se ejecuta en los teléfonos.")
    salida = copy.deepcopy(options) if isinstance(options, dict) else {}
    if modo == TANDAS:
        n = motor.validar_tanda(tanda)
        if n < 1:
            raise ValueError("Las tandas empiezan en 1 teléfono.")
        salida.update(parallel=True, batch=n)
    else:
        salida.update(parallel=modo == TODOS, batch=0)
    return salida


SOLO_TODOS = ("envio_de_mensaje.py",)


def necesita_todos(script):
    """«Envío de mensaje» solo sirve con todos los teléfonos a la vez (se esperan entre sí). La Ronda completa ya
    pone sus etapas de envío todos a la vez por su cuenta."""
    return getattr(script, "archivo", "") in SOLO_TODOS


def forzar_modo(script, options):
    """(options, cambiado): para los scripts que lo necesitan, todos a la vez sin tandas; el resto, igual."""
    if not necesita_todos(script):
        return options, False
    antes = modo_de(options)[0]
    return con_modo(options, TODOS), antes != TODOS


def revisar_modo(script, modo):
    if necesita_todos(script) and modo != TODOS:
        raise ValueError("«Envío de mensaje» necesita «Todos a la vez»: los teléfonos se esperan entre sí.")


def texto_modo(options):
    modo, n = modo_de(options)
    return f"De {n} en {n}" if modo == TANDAS else modo


def campo_perfil(script):
    """Clave del parámetro de perfil del script, o None si no tiene."""
    parametros = getattr(script, "parametros", {}) or {}
    return next((k for k in CAMPOS_PERFIL if k in parametros), None)


def perfil_de(script, params):
    clave = campo_perfil(script)
    if not clave:
        return ""
    valor = (params or {}).get(clave, script.parametros[clave])
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(v).strip() for v in valor if str(v).strip())
    return str(valor).strip()


def con_perfil(script, params, texto):
    """Copia de params con el perfil escrito en su parámetro. Las listas aceptan comas o saltos de línea."""
    salida = copy.deepcopy(params) if isinstance(params, dict) else {}
    clave = campo_perfil(script)
    if not clave:
        return salida
    texto = str(texto or "").strip()
    if not texto:
        raise ValueError("Escribe el perfil donde se hará la ronda.")
    if isinstance(script.parametros[clave], (list, tuple)):
        salida[clave] = [p.strip() for p in texto.replace("\n", ",").split(",") if p.strip()]
    else:
        salida[clave] = texto
    return salida


def base_de(script, preset):
    """Parámetros y options de partida para un script: los de su configuración guardada sobre los de fábrica."""
    preset = preset if isinstance(preset, dict) else {}
    params = copy.deepcopy(getattr(script, "parametros", {}) or {})
    guardados = preset.get("params", {})
    if isinstance(guardados, dict):
        params.update({k: copy.deepcopy(v) for k, v in guardados.items() if k in params})
    options = preset.get("options", {})
    return params, copy.deepcopy(options) if isinstance(options, dict) else {}
