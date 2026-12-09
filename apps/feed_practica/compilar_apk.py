"""Compila Feed de Práctica sin Gradle ni Android Studio: solo el JDK y el Android SDK (build-tools y una plataforma).

Uso:
    python compilar_apk.py --sdk "C:\\ruta\\al\\Android\\Sdk"

Deja FeedPractica.apk en esta carpeta, firmada con una clave de depuración (debug.keystore, se crea la
primera vez). Para instalarla en los teléfonos: pestaña Archivos de Login Control → "Instalar APK".
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PAQUETE = "co.logincontrol.practica"
MIN_SDK, TARGET_SDK = "26", "34"
EXE = ".exe" if os.name == "nt" else ""
BAT = ".bat" if os.name == "nt" else ""


def ultimo(patron):
    encontrados = sorted(glob.glob(patron), key=lambda p: [int(x) if x.isdigit() else x
                                                            for x in os.path.basename(p).replace("-", ".").split(".")])
    return encontrados[-1] if encontrados else None


def correr(cmd):
    print(">", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"Falló: {os.path.basename(cmd[0])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sdk", default=os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"),
                    help="carpeta del Android SDK (o variable ANDROID_HOME)")
    ap.add_argument("--salida", default=os.path.join(AQUI, "FeedPractica.apk"))
    args = ap.parse_args()
    if not args.sdk or not os.path.isdir(args.sdk):
        sys.exit("No encontré el Android SDK. Pasa --sdk o define ANDROID_HOME.")

    tools = ultimo(os.path.join(args.sdk, "build-tools", "*"))
    plataforma = ultimo(os.path.join(args.sdk, "platforms", "android-*"))
    if not tools or not plataforma:
        sys.exit("Al SDK le faltan build-tools o una plataforma (sdkmanager \"build-tools;35.0.1\" \"platforms;android-34\").")
    if int(os.path.basename(tools).split(".")[0]) < 35:
        # El d8 de build-tools 34 (R8 8.2.2) se cae con NullPointerException al compilar esta app con el JDK 21.
        sys.exit(f"build-tools {os.path.basename(tools)} es muy viejo: instala build-tools 35.0.1 o más nuevo.")
    android_jar = os.path.join(plataforma, "android.jar")
    aapt2 = os.path.join(tools, "aapt2" + EXE)
    d8 = os.path.join(tools, "d8" + BAT)
    zipalign = os.path.join(tools, "zipalign" + EXE)
    apksigner = os.path.join(tools, "apksigner" + BAT)
    javac, keytool = shutil.which("javac"), shutil.which("keytool")
    if not javac or not keytool:
        sys.exit("Falta el JDK (javac y keytool) en el PATH.")

    manifest = os.path.join(AQUI, "app", "src", "main", "AndroidManifest.xml")
    fuentes = glob.glob(os.path.join(AQUI, "app", "src", "main", "java", "**", "*.java"), recursive=True)
    with tempfile.TemporaryDirectory() as tmp:
        # El manifest no lleva package= (Android Studio lo toma de build.gradle), pero aapt2 lo exige:
        # se compila una copia con el paquete puesto.
        with open(manifest, encoding="utf-8") as f:
            texto = f.read()
        copia = os.path.join(tmp, "AndroidManifest.xml")
        with open(copia, "w", encoding="utf-8") as f:
            f.write(texto.replace("<manifest ", f'<manifest package="{PAQUETE}" ', 1))
        base = os.path.join(tmp, "base.apk")
        correr([aapt2, "link", "-o", base, "--manifest", copia, "-I", android_jar,
                "--min-sdk-version", MIN_SDK, "--target-sdk-version", TARGET_SDK])
        clases = os.path.join(tmp, "clases")
        correr([javac, "-encoding", "UTF-8", "--release", "8", "-classpath", android_jar, "-d", clases] + fuentes)
        dex = os.path.join(tmp, "dex")
        os.makedirs(dex)
        jar = os.path.join(tmp, "clases.jar")
        with zipfile.ZipFile(jar, "w") as z:
            for ruta in glob.glob(os.path.join(clases, "**", "*.class"), recursive=True):
                z.write(ruta, os.path.relpath(ruta, clases).replace(os.sep, "/"))
        correr([d8, "--min-api", MIN_SDK, "--lib", android_jar, "--output", dex, jar])
        with zipfile.ZipFile(base, "a") as z:
            z.write(os.path.join(dex, "classes.dex"), "classes.dex")
        alineado = os.path.join(tmp, "alineado.apk")
        correr([zipalign, "-f", "4", base, alineado])

        clave = os.path.join(AQUI, "debug.keystore")
        if not os.path.exists(clave):
            correr([keytool, "-genkeypair", "-keystore", clave, "-storepass", "android", "-keypass", "android",
                    "-alias", "practica", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                    "-dname", "CN=Feed de Practica,O=Laboratorio"])
        correr([apksigner, "sign", "--ks", clave, "--ks-pass", "pass:android", "--key-pass", "pass:android",
                "--ks-key-alias", "practica", "--out", args.salida, alineado])
    print(f"\nListo: {args.salida}")


if __name__ == "__main__":
    main()
