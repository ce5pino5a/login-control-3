"""Cola de eventos de la ventana atendida por tramos (3-12-2026).

Con decenas de teléfonos, los scripts mandan muchos avisos de progreso por segundo. Atenderlos todos de una vez
dejaba la ventana sin redibujar un rato. Aquí:
- `agrupar` quita los avisos que ya no sirven porque detrás hay uno más nuevo del mismo tipo y teléfono
  (progreso y estado de un teléfono, lista de teléfonos). La ventana pinta siempre el estado actual, así que
  el resultado en pantalla es el mismo.
- `atender` trabaja como mucho `presupuesto` segundos por vuelta; lo que sobra queda para la vuelta siguiente,
  en el mismo orden.
Nada de esto cambia qué se hace con cada evento: solo cuándo y cuántas veces se repinta lo mismo.
"""
import queue
import time

PRESUPUESTO = 0.05   # segundos de trabajo por vuelta
PRONTO_MS = 15       # si quedan eventos, la siguiente vuelta llega antes que las 80 ms normales


def clave(evento):
    """Qué evento sustituye a cuál: el más nuevo con la misma clave deja sin efecto a los anteriores."""
    if not evento:
        return None
    if evento[0] == "devices":
        return ("devices",)
    if evento[0] == "script" and len(evento) >= 3:
        if evento[1] == "progreso" and isinstance(evento[2], dict) and "serie" in evento[2]:
            return ("progreso", evento[2]["serie"])
        if evento[1] == "estado" and isinstance(evento[2], (tuple, list)) and evento[2]:
            return ("estado", evento[2][0])
    return None


def agrupar(eventos):
    """Lista sin los eventos sustituidos por uno posterior; el resto, en su orden."""
    vistos, quedan = set(), []
    for evento in reversed(eventos):
        k = clave(evento)
        if k is not None:
            if k in vistos:
                continue
            vistos.add(k)
        quedan.append(evento)
    quedan.reverse()
    return quedan


def atender(pendientes, cola, manejar, al_fallar, presupuesto=PRESUPUESTO, reloj=time.monotonic):
    """Pasa a `pendientes` (deque) lo que haya en `cola`, agrupa y atiende hasta agotar el presupuesto.
    Devuelve True si quedan eventos para la vuelta siguiente."""
    while True:
        try:
            pendientes.append(cola.get_nowait())
        except queue.Empty:
            break
    if len(pendientes) > 1:
        agrupados = agrupar(list(pendientes))
        pendientes.clear()
        pendientes.extend(agrupados)
    limite = reloj() + presupuesto
    while pendientes:
        evento = pendientes.popleft()
        try:
            manejar(evento)
        except Exception as e:  # un evento roto no debe parar los demás
            al_fallar(evento, e)
        if reloj() >= limite:
            break
    return bool(pendientes)
