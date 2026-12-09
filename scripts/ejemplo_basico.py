"""Primer script: abrir la app de práctica, buscar una cuenta y guardar una captura de su perfil.

Úsalo para la primera clase: muestra abrir_app, esperar, tocar, escribir y captura, sin decisiones.
"""
import re

NOMBRE = "Ejemplo básico: buscar una cuenta"
DESCRIPCION = "Abre Feed de Práctica, busca la cuenta, entra al perfil y guarda una captura."
PARAMETROS = {"cuenta": "demo_ana"}

PAQUETE = "co.logincontrol.practica"


def ejecutar(tel, p):
    tel.abrir_app(PAQUETE)                                   # 1. abrir la app
    tel.tocar(tel.esperar(desc="Buscar", exacto=True))       # 2. esperar el botón y tocarlo
    tel.tocar(tel.esperar(desc="Campo de búsqueda"))         # 3. tocar el campo
    tel.borrar_campo()
    tel.escribir(p["cuenta"])                                # 4. escribir
    tel.tocar(tel.esperar(desc=f"Cuenta {p['cuenta']}", exacto=True))
    tel.esperar(texto=f"@{p['cuenta']}", exacto=True)        # 5. comprobar que llegamos
    ruta = tel.captura(f"perfil_{p['cuenta']}")              # 6. guardar una captura
    reels = tel.buscar_todos(desc=re.compile(r"^Reel"))         # re.compile: patrón (aquí, "empieza por Reel")
    tel.log(f"perfil de @{p['cuenta']} con {len(reels)} reels a la vista; captura en {ruta}")
    return [{"cuenta": p["cuenta"], "reels a la vista": len(reels), "captura": ruta}]
