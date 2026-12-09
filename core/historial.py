"""Historial de Scripts legible (3-12-2026, auditoría 18), sin widgets.

Lee lo mismo que siempre (logs/scripts/<id>/ejecucion.json, vía RunHistory.list) y lo convierte en texto: perfil,
resultado por etapa, filtros y un detalle sin JSON. No cambia nada de lo que se guarda.
"""
from datetime import datetime

ESTADOS = ("Todos", "terminada", "con errores", "detenida", "interrumpida", "en curso")
TODAS = "Todas"


def _fecha(texto, formato="%d/%m %H:%M"):
    try:
        return datetime.fromisoformat(texto).strftime(formato)
    except (TypeError, ValueError):
        return texto or ""


def duracion(row):
    try:
        segundos = int((datetime.fromisoformat(row["fin"]) - datetime.fromisoformat(row["inicio"])).total_seconds())
    except (KeyError, TypeError, ValueError):
        return ""
    if segundos < 60:
        return f"{segundos} s"
    if segundos < 3600:
        return f"{segundos // 60} min {segundos % 60:02d} s"
    return f"{segundos // 3600} h {segundos % 3600 // 60:02d} min"


def perfil(row):
    """El perfil o las cuentas con que corrió: «santiago», «@a, @b +3», «facebook.com/…»."""
    params = row.get("params") or {}
    if not isinstance(params, dict):
        return ""
    for clave in ("perfil", "instagram", "facebook", "perfil_facebook"):
        valor = params.get(clave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    for clave in ("cuentas", "perfiles"):
        valor = params.get(clave)
        if isinstance(valor, str):
            valor = [v for v in valor.splitlines() if v.strip()]
        if isinstance(valor, list) and valor:
            nombres = [str(v).strip() for v in valor if str(v).strip()]
            return ", ".join(nombres[:2]) + (f" +{len(nombres) - 2}" if len(nombres) > 2 else "")
    return ""


def telefonos(row):
    series = row.get("series") or []
    return len(series) if isinstance(series, list) else 0


def resultado(row):
    """Una línea: por etapa en las rutinas por etapas («Ronda Instagram ✓ · Envío ✗ 3»), si no el resumen."""
    etapas = row.get("resultados")
    if isinstance(etapas, list) and etapas:
        partes = []
        for r in etapas:
            if not isinstance(r, dict):
                continue
            texto = str(r.get("resultado", ""))
            marca = ("–" if texto in ("omitida", "no empezó (detenida)") else
                     "✗" if r.get("con_error") or "error" in texto else "✓")
            partes.append(f"{r.get('etapa', '?')} {marca}" + (f" {r['con_error']}" if r.get("con_error") else ""))
        return " · ".join(partes)
    fallidos = row.get("fallidos") or []
    if fallidos:
        return f"{len(fallidos)} con error de {telefonos(row) or '?'}"
    return row.get("resumen", "")


def filtrar(rows, texto="", estado=ESTADOS[0], rutina=TODAS):
    texto = texto.strip().lower()
    salida = []
    for row in rows:
        if estado != ESTADOS[0] and row.get("estado") != estado:
            continue
        if rutina != TODAS and row.get("nombre", row.get("script", "")) != rutina:
            continue
        if texto and texto not in " ".join((str(row.get("nombre", "")), perfil(row), str(row.get("resumen", "")),
                                            str(row.get("script", "")))).lower():
            continue
        salida.append(row)
    return salida


def _opciones(options):
    if not isinstance(options, dict):
        return ""
    if options.get("batch"):
        modo = f"en tandas de {options['batch']}"
    else:
        modo = "teléfonos en paralelo" if options.get("parallel") else "un teléfono a la vez"
    ciclos = options.get("cycles", 1)
    partes = [modo, "ciclos continuos" if ciclos == 0 else f"{ciclos} ciclo(s)",
              f"reintentos {options.get('retries', 0)}", f"validar antes: {'sí' if options.get('preflight') else 'no'}"]
    return " · ".join(partes)


def _valor(v):
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v) if v else "(vacío)"
    return str(v) if v not in ("", None) else "(vacío)"


def detalle(row, etiqueta=lambda clave: clave, nombre=lambda serie: serie):
    """El detalle de una ejecución en líneas de texto (sin JSON). etiqueta(clave) da el nombre legible de un
    parámetro (ETIQUETAS del script) y nombre(serie) el del teléfono."""
    lineas = [row.get("nombre", row.get("script", "Rutina")), ""]
    fin = _fecha(row.get("fin"), "%H:%M") if row.get("fin") else "—"
    lineas.append(f"Estado: {row.get('estado', '')} · inicio {_fecha(row.get('inicio'))} · fin {fin}"
                  + (f" ({duracion(row)})" if duracion(row) else ""))
    if perfil(row):
        lineas.append(f"Perfil o cuentas: {perfil(row)}")
    fallidos = row.get("fallidos") or []
    lineas.append(f"Teléfonos: {telefonos(row)}" + (f" · con error: {len(fallidos)}" if fallidos else ""))
    if row.get("resumen"):
        lineas.append(f"Resumen: {row['resumen']}")
    etapas = row.get("resultados")
    if isinstance(etapas, list) and etapas:
        lineas += ["", "Etapas:"]
        for i, r in enumerate(etapas, 1):
            if not isinstance(r, dict):
                continue
            extra = []
            if r.get("telefonos") is not None:
                extra.append(f"{r['telefonos']} teléfono(s)")
            if r.get("sin_app"):
                extra.append(f"{r['sin_app']} sin la app")
            if r.get("sin_sesion"):
                extra.append(f"{r['sin_sesion']} sin sesión")
            if r.get("con_error"):
                extra.append(f"{r['con_error']} con error")
            lineas.append(f"  {i}. {r.get('etapa', '?')}: {r.get('resultado', '')}"
                          + (f" ({', '.join(extra)})" if extra else ""))
    elif isinstance(row.get("etapas"), list) and row["etapas"]:
        lineas += ["", "Etapas: " + " → ".join(str(e) for e in row["etapas"])]
    params = row.get("params") or {}
    if isinstance(params, dict) and params:
        lineas += ["", "Parámetros:"]
        lineas += [f"  {etiqueta(k)}: {_valor(v)}" for k, v in params.items()]
    if _opciones(row.get("options")):
        lineas += ["", f"Cómo corrió: {_opciones(row.get('options'))}"]
    errores = row.get("errores") or {}
    if isinstance(errores, dict) and errores:
        lineas += ["", "Teléfonos con error:"]
        lineas += [f"  {nombre(s)}: {e}" for s, e in errores.items()]
    elif fallidos:
        lineas += ["", "Teléfonos con error: " + ", ".join(nombre(s) for s in fallidos)]
    lineas += ["", f"Carpeta: {row.get('carpeta', '')}"]
    return "\n".join(lineas)
