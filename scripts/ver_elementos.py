"""Herramienta para escribir scripts: lista los elementos de la pantalla actual con su texto,
descripción, id, centro y estado. Así sabes qué poner en tel.buscar(...) y tel.esperar(...).
"""
NOMBRE = "Ver elementos de la pantalla"
DESCRIPCION = "Lista lo que uiautomator ve en la pantalla actual (no toca nada)."
PARAMETROS = {"solo_tocables": False}


def ejecutar(tel, p):
    filas = []
    for e in tel.elementos():
        if p["solo_tocables"] and not e.get("tocable"):
            continue
        filas.append({"texto": e.texto, "descripción": e.descripcion, "id": e.id, "clase": e.get("clase", ""),
                      "centro": f"{e.centro[0]},{e.centro[1]}", "activo": "sí" if e.activo else ""})
    tel.log(f"{len(filas)} elemento(s) en pantalla")
    return filas
