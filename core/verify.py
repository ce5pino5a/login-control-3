"""Reproducción verificada de macros.

En vez de tocar a ciegas por posición, cada teléfono busca el mismo botón que se tocó al
grabar (por su texto, descripción o identificador), espera a que aparezca, lo toca y sigue.
Al final compara la pantalla con la grabada. Cada teléfono va a su ritmo; los que fallan se
detienen en ese paso y quedan en un informe con captura.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .adb import safe_name

FIND_TIMEOUT = 15  # segundos esperando a que aparezca el botón de un paso
FINAL_MATCH = 0.5  # parte de la pantalla final grabada que tiene que reconocerse al terminar
MAX_DISMISS = 2  # ventanas emergentes que se pueden cerrar por paso
# Botones que cierran un aviso sin decidir nada por el usuario.
DISMISS = {"ahora no", "not now", "cerrar", "close", "omitir", "skip", "más tarde", "mas tarde", "later",
           "no, gracias", "no thanks"}
TARGET_KEYS = ("id", "texto", "descripcion", "clase")


def _area(e):
    x1, y1, x2, y2 = e["limites"]
    return (x2 - x1) * (y2 - y1)


def _contains(e, x, y):
    x1, y1, x2, y2 = e["limites"]
    return x1 <= x <= x2 and y1 <= y <= y2


def element_at(elements, x, y):
    """Lo que hay bajo el dedo: el elemento más pequeño con texto, descripción o id que contiene el punto."""
    hits = [e for e in elements if _contains(e, x, y) and (e["texto"] or e["descripcion"] or e["id"])]
    if not hits:
        return None
    e = min(hits, key=_area)
    return {k: e[k] for k in TARGET_KEYS}


def describe(target):
    return target.get("texto") or target.get("descripcion") or target.get("id") or "botón"


def find_target(elements, target, fx, fy):
    """El elemento que corresponde al grabado. Si tenía texto o descripción, tiene que coincidir
    (no se toca "otro" botón parecido); el id solo basta para botones sin texto. Si hay varios,
    gana el más cercano a la posición grabada (fx, fy en fracción de pantalla)."""
    label = target.get("texto") or target.get("descripcion")
    width = max((e["limites"][2] for e in elements), default=1) or 1
    height = max((e["limites"][3] for e in elements), default=1) or 1
    best = None
    for e in elements:
        same_label = bool(label) and label in (e["texto"], e["descripcion"])
        same_id = bool(target.get("id")) and e["id"] == target["id"]
        if label and not same_label:
            continue
        if not label and not same_id:
            continue
        cx, cy = e["centro"]
        key = (0 if same_id or not target.get("id") else 1, (cx / width - fx) ** 2 + (cy / height - fy) ** 2)
        if best is None or key < best[0]:
            best = (key, e)
    return best[1] if best else None


# Su texto es un estado ("Activado", "Desactivado"), que cambia de un teléfono a otro en la misma pantalla.
TOGGLE_CLASSES = {"Switch", "SwitchCompat", "CheckBox", "RadioButton", "ToggleButton", "CompoundButton"}


def signature(elements):
    """Huella de una pantalla: ids y títulos cortos, que identifican la pantalla y cambian poco entre
    teléfonos. Fuera quedan los estados de interruptores, los resúmenes de ajustes (muestran valores,
    como el nombre de la red Wi-Fi) y los textos con números (contadores, horas)."""
    sig = {f"id:{e['id']}" for e in elements if e["id"]}
    for e in elements:
        label = (e["texto"] or e["descripcion"]).strip()
        if (0 < len(label) <= 40 and e["clase"] not in TOGGLE_CLASSES and e["id"] != "summary"
                and not any(c.isdigit() for c in label)):
            sig.add(f"t:{label}")
    return sorted(sig)


def similarity(recorded, elements):
    if not recorded:
        return 1.0
    return len(set(recorded) & set(signature(elements))) / len(recorded)


class VerifiedRun:
    """Una reproducción verificada en varios teléfonos; la crea Player.play."""

    def __init__(self, ctrl, macro, do_step, on_event, stop, repeats, pause, speed, name):
        self.ctrl, self.macro, self.do_step, self.on_event = ctrl, macro, do_step, on_event
        self.stop, self.repeats, self.pause, self.speed, self.name = stop, repeats, pause, speed, name
        self.folder = os.path.join(ctrl.cfg["capture_dir"], f"verificacion_{datetime.now():%Y%m%d_%H%M%S}")
        self.notes = {}  # serie -> avisos (ventanas cerradas)

    def run(self, serials):
        steps = self.macro["pasos"]
        checked = sum(1 for s in steps if s.get("objetivo"))
        self.on_event(f"▶ {self.name} (verificada): {len(steps)} pasos ({checked} con botón comprobado) "
                      f"× {self.repeats} en {len(serials)} teléfono(s)")
        with ThreadPoolExecutor(max(1, min(32, len(serials)))) as ex:
            results = list(zip(serials, ex.map(self.phone, serials)))
        return self.report(results)

    # Un teléfono

    def phone(self, serial):
        """Devuelve ("ok" | "fallo" | "detenida", detalle)."""
        where = "al empezar"
        try:
            for n in range(1, self.repeats + 1):
                for i, step in enumerate(self.macro["pasos"], 1):
                    where = f"paso {i}" + (f" (pasada {n})" if self.repeats > 1 else "")
                    if self.stop.wait(step.get("espera", 0) / self.speed):
                        return "detenida", where
                    target = step.get("objetivo")
                    if target and step["tipo"] in ("tocar", "mantener"):
                        e = self.wait_for(serial, target, step, where)
                        if e is None:
                            if self.stop.is_set():
                                return "detenida", where
                            return "fallo", self.fail(serial, where, f"no apareció «{describe(target)}»")
                        x, y = e["centro"]
                        if step["tipo"] == "tocar":
                            self.ctrl.adb.input(serial, f"tap {x} {y}")
                        else:
                            self.ctrl.adb.input(serial, f"swipe {x} {y} {x} {y} {int(step.get('ms', 800))}")
                    else:
                        self.do_step(serial, step)
                    if step.get("ms") and self.stop.wait(step["ms"] / 1000):
                        return "detenida", where
                if n < self.repeats and self.stop.wait(max(0.0, float(self.pause))):
                    return "detenida", "entre pasadas"
            where = "pantalla final"
            final = self.macro.get("final")
            if final:
                score = 0.0
                for _ in range(3):  # la última pantalla puede estar todavía cargando
                    if self.stop.wait(2):
                        return "detenida", where
                    score = max(score, similarity(final, self.read(serial)))
                    if score >= FINAL_MATCH:
                        break
                if score < FINAL_MATCH:
                    return "fallo", self.fail(serial, where, f"no se parece a la grabada "
                                                             f"({score:.0%} reconocido)")
            return "ok", ""
        except Exception as e:
            return "fallo", self.fail(serial, where, f"error: {e}")

    def read(self, serial):
        try:
            return self.ctrl.elements(serial)
        except RuntimeError:
            return []  # animación o pantalla bloqueada: se vuelve a intentar

    def wait_for(self, serial, target, step, where):
        deadline = time.time() + FIND_TIMEOUT
        dismissed = 0
        while not self.stop.is_set() and time.time() < deadline:
            elements = self.read(serial)
            e = find_target(elements, target, step["x"], step["y"])
            if e:
                return e
            popup = next((x for x in elements
                          if (x["texto"] or x["descripcion"]).strip().lower() in DISMISS), None)
            if popup and dismissed < MAX_DISMISS:
                dismissed += 1
                self.ctrl.adb.input(serial, "tap {} {}".format(*popup["centro"]))
                self.notes.setdefault(serial, []).append(
                    f"{where}: cerré «{popup['texto'] or popup['descripcion']}»")
            self.stop.wait(0.5)
        return None

    def fail(self, serial, where, reason):
        text = f"{where}: {reason}"
        try:
            os.makedirs(self.folder, exist_ok=True)
            path = os.path.join(self.folder, f"{safe_name(serial)}_{safe_name(where)}.png")
            with open(path, "wb") as f:
                f.write(self.ctrl.adb.screencap(serial))
        except Exception as e:
            text += f" (sin captura: {e})"
        return text

    # Informe

    def report(self, results):
        ok = [s for s, (state, _) in results if state == "ok"]
        failed = [(s, detail) for s, (state, detail) in results if state == "fallo"]
        stopped = [(s, detail) for s, (state, detail) in results if state == "detenida"]
        lines = [f"{'✔' if not failed else '⚠'} {self.name} (verificada): {len(ok)} de {len(results)} "
                 f"completaron correctamente"
                 + (f" · {len(failed)} con problemas" if failed else "")
                 + (f" · {len(stopped)} detenidos" if stopped else "")]
        for serial, detail in failed:
            lines.append(f"  ✖ {self.ctrl.label(serial)} — {detail}")
        for serial, detail in stopped:
            lines.append(f"  ■ {self.ctrl.label(serial)} — detenida en {detail}")
        for serial, notes in self.notes.items():
            for note in notes:
                lines.append(f"  · {self.ctrl.label(serial)} — {note}")
        if failed:
            lines.append(f"  Capturas de los fallos en {self.folder}")
            try:
                # utf-8-sig: el Bloc de notas y PowerShell lo abren con las tildes bien.
                with open(os.path.join(self.folder, "informe.txt"), "w", encoding="utf-8-sig") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
        for line in lines:
            self.on_event(line)
        return not stopped
