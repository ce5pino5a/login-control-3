#!/usr/bin/env python3
"""
Quita los metadatos de imágenes JPEG, PNG y WebP sin recomprimir.

Solo usa la librería estándar de Python. Los datos de imagen (los píxeles codificados)
se copian byte a byte: la calidad no cambia y el resultado se verifica al final.

Se elimina: EXIF (cámara, fecha, GPS...), XMP, IPTC/Photoshop, comentarios,
miniaturas, textos de PNG y datos pegados tras el final.
Se conserva: perfil de color ICC (para que los colores no cambien), la orientación
(para que una foto vertical no aparezca girada) y las marcas que indican que una imagen
está hecha con IA: credenciales de contenido C2PA/JUMBF y la etiqueta IPTC
DigitalSourceType del XMP (de todo el XMP solo queda esa etiqueta).

Uso:
  python limpiar_metadatos.py ENTRADA [ENTRADA...] [-o CARPETA_SALIDA]
         [--quitar-icc] [--quitar-orientacion] [--sufijo _limpio] [--zip ARCHIVO.zip]
         [--solo-analizar] [--json]

ENTRADA puede ser un archivo o una carpeta (se procesan sus imágenes, sin subcarpetas
salvo con -r). Sin -o, cada imagen limpia se guarda en una subcarpeta "limpias" junto
al original. El original nunca se modifica.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import zipfile
import zlib
from dataclasses import dataclass, field

EXTENSIONES = {'.jpg', '.jpeg', '.jpe', '.jfif', '.png', '.webp'}
CARPETA_POR_DEFECTO = 'limpias'

# ---------------------------------------------------------------------------
# Marcas de contenido generado con IA (se conservan)
# ---------------------------------------------------------------------------

_FUENTE_IA = re.compile(
    rb'digitalsourcetype/(trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|'
    rb'algorithmicMedia|compositeSynthetic)', re.IGNORECASE)
C2PA_CONSERVADO = 'Credenciales de contenido C2PA/JUMBF (marca de origen/IA)'
IA_CONSERVADO = 'Etiqueta IPTC DigitalSourceType del XMP (marca de IA)'


def tipo_fuente_ia(xmp: bytes) -> str | None:
    """Si el XMP declara que la imagen es generada o compuesta con IA, devuelve el valor."""
    m = _FUENTE_IA.search(xmp)
    return m.group(1).decode('ascii') if m else None


def xmp_minimo(fuente: str) -> bytes:
    """Paquete XMP con una sola etiqueta: IPTC DigitalSourceType."""
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
        f'Iptc4xmpExt:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/{fuente}"/>'
        '</rdf:RDF></x:xmpmeta><?xpacket end="r"?>'
    ).encode('utf-8')


class FormatoNoSoportado(Exception):
    pass


class ArchivoDanado(Exception):
    pass


@dataclass
class Resultado:
    formato: str
    datos: bytes = b''                      # archivo limpio
    eliminado: list = field(default_factory=list)   # descripciones legibles
    conservado: list = field(default_factory=list)
    detalles_exif: dict = field(default_factory=dict)
    huella_imagen: str = ''                 # sha256 de los datos de imagen


# ---------------------------------------------------------------------------
# EXIF (TIFF) — solo lectura de lo que interesa para el informe
# ---------------------------------------------------------------------------

def leer_exif(tiff: bytes) -> dict:
    """Devuelve orientación, cámara, fecha, software y si hay GPS. Nunca lanza excepción."""
    info: dict = {}
    try:
        if tiff[:2] == b'II':
            e = '<'
        elif tiff[:2] == b'MM':
            e = '>'
        else:
            return info
        if struct.unpack(e + 'H', tiff[2:4])[0] != 42:
            return info
        ifd = struct.unpack(e + 'I', tiff[4:8])[0]
        n = struct.unpack(e + 'H', tiff[ifd:ifd + 2])[0]
        info['entradas'] = n
        for i in range(min(n, 500)):
            p = ifd + 2 + i * 12
            tag, tipo, cuenta = struct.unpack(e + 'HHI', tiff[p:p + 8])
            valor = tiff[p + 8:p + 12]

            def texto() -> str:
                if tipo != 2:
                    return ''
                if cuenta <= 4:
                    raw = valor[:cuenta]
                else:
                    off = struct.unpack(e + 'I', valor)[0]
                    raw = tiff[off:off + min(cuenta, 200)]
                return raw.split(b'\0')[0].decode('utf-8', 'replace').strip()

            if tag == 0x0112 and tipo == 3:
                info['orientacion'] = struct.unpack(e + 'H', valor[:2])[0]
            elif tag == 0x010F:
                info['marca'] = texto()
            elif tag == 0x0110:
                info['modelo'] = texto()
            elif tag == 0x0132:
                info['fecha'] = texto()
            elif tag == 0x0131:
                info['software'] = texto()
            elif tag == 0x013B:
                info['autor'] = texto()
            elif tag == 0x8825:
                info['gps'] = True
    except (struct.error, IndexError, ValueError):
        pass
    return {k: v for k, v in info.items() if v not in ('', None)}


def exif_solo_orientacion(orientacion: int) -> bytes:
    """Bloque EXIF mínimo (big-endian) con una sola etiqueta: Orientation."""
    tiff = b'MM\x00\x2a' + struct.pack('>I', 8)
    tiff += struct.pack('>H', 1)                                 # 1 entrada
    tiff += struct.pack('>HHI', 0x0112, 3, 1) + struct.pack('>HH', orientacion, 0)
    tiff += struct.pack('>I', 0)                                 # no hay más IFD
    return b'Exif\x00\x00' + tiff


def describir_exif(info: dict) -> str:
    partes = []
    camara = ' '.join(x for x in (info.get('marca'), info.get('modelo')) if x)
    if camara:
        partes.append(f'cámara: {camara}')
    if info.get('fecha'):
        partes.append(f'fecha: {info["fecha"]}')
    if info.get('software'):
        partes.append(f'software: {info["software"]}')
    if info.get('autor'):
        partes.append(f'autor: {info["autor"]}')
    if info.get('gps'):
        partes.append('UBICACIÓN GPS')
    return 'EXIF' + (f' ({", ".join(partes)})' if partes else '')


# ---------------------------------------------------------------------------
# JPEG
# ---------------------------------------------------------------------------

SOF_MARKERS = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def limpiar_jpeg(data: bytes, quitar_icc: bool, quitar_orientacion: bool) -> Resultado:
    if data[:2] != b'\xFF\xD8':
        raise ArchivoDanado('no empieza como un JPEG')

    r = Resultado('JPEG')
    salida = bytearray(b'\xFF\xD8')
    imagen = hashlib.sha256()
    orientacion = None
    icc_guardado = False
    vistos_eliminados: dict[str, int] = {}

    def eliminar(nombre: str) -> None:
        vistos_eliminados[nombre] = vistos_eliminados.get(nombre, 0) + 1

    pos = 2
    n = len(data)
    insertar_orientacion_en = None   # índice de 'salida' donde va el EXIF mínimo
    fin_encontrado = False

    while pos < n:
        if data[pos] != 0xFF:
            raise ArchivoDanado(f'se esperaba un marcador en el byte {pos}')
        while pos < n and data[pos] == 0xFF:      # bytes de relleno 0xFF
            pos += 1
        if pos >= n:
            break
        marcador = data[pos]
        pos += 1

        if marcador == 0xD9:                      # EOI
            salida += b'\xFF\xD9'
            fin_encontrado = True
            break
        if marcador in (0x01,) or 0xD0 <= marcador <= 0xD7:
            salida += bytes([0xFF, marcador])     # sin longitud
            continue

        if pos + 2 > n:
            raise ArchivoDanado('segmento truncado')
        longitud = struct.unpack('>H', data[pos:pos + 2])[0]
        if longitud < 2 or pos + longitud > n:
            raise ArchivoDanado('longitud de segmento no válida')
        cuerpo = data[pos + 2:pos + longitud]
        segmento = bytes([0xFF, marcador]) + data[pos:pos + longitud]
        pos += longitud

        if marcador == 0xE0:                      # APP0
            if cuerpo.startswith(b'JFIF\x00'):
                # Se conserva la cabecera JFIF pero sin su miniatura opcional.
                if len(cuerpo) >= 14:
                    base = cuerpo[:12] + b'\x00\x00'
                    if len(cuerpo) > 14:
                        eliminar('Miniatura JFIF')
                    salida += b'\xFF\xE0' + struct.pack('>H', len(base) + 2) + base
                else:
                    salida += segmento
                if insertar_orientacion_en is None:
                    insertar_orientacion_en = len(salida)
            else:
                eliminar('Extensión JFIF (JFXX/miniatura)' if cuerpo.startswith(b'JFXX') else 'APP0 desconocido')
        elif marcador == 0xE1:                    # APP1: EXIF o XMP
            if cuerpo.startswith(b'Exif\x00\x00'):
                info = leer_exif(cuerpo[6:])
                r.detalles_exif.update(info)
                if info.get('orientacion'):
                    orientacion = info['orientacion']
                # Un EXIF que solo trae la orientación (p. ej. uno ya limpiado) no es un dato
                # a quitar: se reescribe igual más abajo.
                if not (info.get('entradas') == 1 and 'orientacion' in info and not quitar_orientacion):
                    eliminar(describir_exif(info))
            elif cuerpo.startswith(b'http://ns.adobe.com/xap/1.0/'):
                fuente = tipo_fuente_ia(cuerpo)
                if fuente:
                    minimo = b'http://ns.adobe.com/xap/1.0/\x00' + xmp_minimo(fuente)
                    if cuerpo != minimo:
                        eliminar('XMP (salvo la marca de IA)')
                    salida += b'\xFF\xE1' + struct.pack('>H', len(minimo) + 2) + minimo
                    if IA_CONSERVADO not in r.conservado:
                        r.conservado.append(IA_CONSERVADO)
                else:
                    eliminar('XMP')
            elif cuerpo.startswith(b'http://ns.adobe.com/xmp/extension/'):
                eliminar('XMP extendido')
            else:
                eliminar('APP1 desconocido')
        elif marcador == 0xE2:                    # APP2: ICC, MPF, FlashPix
            if cuerpo.startswith(b'ICC_PROFILE\x00') and not quitar_icc:
                salida += segmento
                icc_guardado = True
            elif cuerpo.startswith(b'ICC_PROFILE\x00'):
                eliminar('Perfil de color ICC')
            elif cuerpo.startswith(b'MPF\x00'):
                eliminar('MPF (imágenes secundarias)')
            else:
                eliminar('APP2 (FlashPix u otros)')
        elif marcador == 0xED:
            eliminar('IPTC / Photoshop')
        elif marcador == 0xEB:                    # APP11: C2PA/JUMBF, se conserva
            salida += segmento
            if C2PA_CONSERVADO not in r.conservado:
                r.conservado.append(C2PA_CONSERVADO)
        elif marcador == 0xEE:                    # Adobe: afecta a la conversión de color
            if cuerpo.startswith(b'Adobe'):
                salida += segmento
            else:
                eliminar('APP14 desconocido')
        elif 0xE3 <= marcador <= 0xEF:
            eliminar(f'APP{marcador - 0xE0} (datos de fabricante)')
        elif marcador == 0xFE:
            eliminar('Comentario')
        elif marcador == 0xDA:                    # SOS: copiar datos comprimidos hasta el siguiente marcador
            salida += segmento
            imagen.update(segmento)
            inicio = pos
            while pos < n:
                if data[pos] == 0xFF and pos + 1 < n:
                    sig = data[pos + 1]
                    if sig == 0x00 or 0xD0 <= sig <= 0xD7 or sig == 0xFF:
                        pos += 2 if sig != 0xFF else 1
                        continue
                    break
                pos += 1
            entropia = data[inicio:pos]
            salida += entropia
            imagen.update(entropia)
        else:                                     # DQT, DHT, SOFn, DRI, DAC, DNL, EXP...
            salida += segmento
            if marcador in SOF_MARKERS or marcador in (0xDB, 0xC4, 0xDD, 0xCC):
                imagen.update(segmento)

    if not fin_encontrado:
        raise ArchivoDanado('falta el marcador de fin de imagen (archivo incompleto)')
    if pos < n and data[pos:].strip(b'\x00'):
        eliminar('Datos ocultos tras el final de la imagen')

    if orientacion and orientacion != 1 and not quitar_orientacion:
        bloque = exif_solo_orientacion(orientacion)
        seg = b'\xFF\xE1' + struct.pack('>H', len(bloque) + 2) + bloque
        donde = insertar_orientacion_en if insertar_orientacion_en is not None else 2
        salida[donde:donde] = seg
        r.conservado.append(f'Orientación ({orientacion}) — solo esa etiqueta, para que no salga girada')
    elif orientacion and orientacion != 1:
        eliminar(f'Orientación ({orientacion})')
    if icc_guardado:
        r.conservado.append('Perfil de color ICC')

    r.eliminado = [f'{k} ×{v}' if v > 1 else k for k, v in vistos_eliminados.items()]
    r.datos = bytes(salida)
    r.huella_imagen = imagen.hexdigest()
    return r


# ---------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------

PNG_FIRMA = b'\x89PNG\r\n\x1a\n'
# Bloques que afectan a cómo se ve la imagen: se conservan.
PNG_CONSERVAR = {
    b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS', b'gAMA', b'cHRM', b'sRGB',
    b'sBIT', b'bKGD', b'pHYs', b'acTL', b'fcTL', b'fdAT', b'cICP', b'mDCv', b'cLLi',
}
PNG_NOMBRES = {
    b'tEXt': 'Texto (tEXt)', b'zTXt': 'Texto comprimido (zTXt)', b'iTXt': 'Texto internacional (iTXt)',
    b'eXIf': 'EXIF', b'tIME': 'Fecha de modificación (tIME)', b'caBX': 'C2PA / JUMBF (credenciales de contenido)',
    b'iCCP': 'Perfil de color ICC', b'hIST': 'Histograma', b'sPLT': 'Paleta sugerida', b'oFFs': 'Desplazamiento',
    b'pCAL': 'Calibración', b'sCAL': 'Escala física', b'iDOT': 'Datos de Apple (iDOT)',
}


def limpiar_png(data: bytes, quitar_icc: bool, quitar_orientacion: bool) -> Resultado:
    if not data.startswith(PNG_FIRMA):
        raise ArchivoDanado('no empieza como un PNG')
    r = Resultado('PNG')
    salida = bytearray(PNG_FIRMA)
    imagen = hashlib.sha256()
    vistos: dict[str, int] = {}
    pos = 8
    n = len(data)
    fin = False

    while pos + 8 <= n:
        longitud = struct.unpack('>I', data[pos:pos + 4])[0]
        tipo = data[pos + 4:pos + 8]
        total = 12 + longitud
        if pos + total > n:
            raise ArchivoDanado(f'bloque {tipo!r} truncado')
        bloque = data[pos:pos + total]
        cuerpo = data[pos + 8:pos + 8 + longitud]
        pos += total

        fuente = (tipo_fuente_ia(cuerpo)
                  if tipo == b'iTXt' and cuerpo.startswith(b'XML:com.adobe.xmp\x00') else None)
        if tipo in PNG_CONSERVAR or (tipo == b'iCCP' and not quitar_icc):
            salida += bloque
            if tipo in (b'IHDR', b'PLTE', b'IDAT', b'fdAT', b'tRNS'):
                imagen.update(bloque)
            if tipo == b'iCCP':
                r.conservado.append('Perfil de color ICC')
        elif tipo == b'caBX':                     # C2PA/JUMBF, se conserva
            salida += bloque
            if C2PA_CONSERVADO not in r.conservado:
                r.conservado.append(C2PA_CONSERVADO)
        elif fuente:                              # XMP con marca de IA: solo queda esa etiqueta
            nuevo = b'XML:com.adobe.xmp\x00\x00\x00\x00\x00' + xmp_minimo(fuente)
            if cuerpo != nuevo:
                vistos['XMP (salvo la marca de IA)'] = vistos.get('XMP (salvo la marca de IA)', 0) + 1
            salida += (struct.pack('>I', len(nuevo)) + b'iTXt' + nuevo
                       + struct.pack('>I', zlib.crc32(b'iTXt' + nuevo) & 0xFFFFFFFF))
            if IA_CONSERVADO not in r.conservado:
                r.conservado.append(IA_CONSERVADO)
        elif not (tipo[0] & 0x20):                # bloque crítico desconocido: no se puede quitar
            salida += bloque
            imagen.update(bloque)
        else:
            nombre = PNG_NOMBRES.get(tipo, f'Bloque {tipo.decode("latin-1")}')
            if tipo == b'iTXt' and cuerpo.startswith(b'XML:com.adobe.xmp\x00'):
                nombre = 'XMP'
            elif tipo in (b'tEXt', b'zTXt', b'iTXt'):
                clave = cuerpo.split(b'\x00', 1)[0].decode('latin-1', 'replace')[:40]
                nombre = f'{nombre}: "{clave}"'
            elif tipo == b'eXIf':
                info = leer_exif(cuerpo)
                r.detalles_exif.update(info)
                nombre = describir_exif(info)
            vistos[nombre] = vistos.get(nombre, 0) + 1

        if tipo == b'IEND':
            fin = True
            break

    if not fin:
        raise ArchivoDanado('falta el bloque IEND (archivo incompleto)')
    if pos < n and data[pos:].strip(b'\x00'):
        vistos['Datos ocultos tras el final de la imagen'] = 1

    r.eliminado = [f'{k} ×{v}' if v > 1 else k for k, v in vistos.items()]
    r.datos = bytes(salida)
    r.huella_imagen = imagen.hexdigest()
    return r


# ---------------------------------------------------------------------------
# WebP
# ---------------------------------------------------------------------------

WEBP_CONSERVAR = {b'VP8 ', b'VP8L', b'VP8X', b'ALPH', b'ANIM', b'ANMF'}


def limpiar_webp(data: bytes, quitar_icc: bool, quitar_orientacion: bool) -> Resultado:
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise ArchivoDanado('no es un WebP válido')
    r = Resultado('WebP')
    tam_riff = struct.unpack('<I', data[4:8])[0]
    fin_riff = min(len(data), 8 + tam_riff)
    trozos = []
    vistos: dict[str, int] = {}
    imagen = hashlib.sha256()
    icc = False
    xmp_ia = False
    pos = 12

    while pos + 8 <= fin_riff:
        tipo = data[pos:pos + 4]
        longitud = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        total = 8 + longitud + (longitud & 1)
        if pos + 8 + longitud > len(data):
            raise ArchivoDanado(f'bloque {tipo!r} truncado')
        trozo = data[pos:pos + 8 + longitud] + (b'\x00' if longitud & 1 else b'')
        cuerpo = data[pos + 8:pos + 8 + longitud]
        pos += total

        if tipo in WEBP_CONSERVAR:
            trozos.append([tipo, trozo])
            if tipo != b'VP8X':
                imagen.update(trozo)
        elif tipo == b'ICCP' and not quitar_icc:
            trozos.append([tipo, trozo])
            icc = True
        elif tipo in (b'C2PA', b'jumb', b'JUMB'):   # C2PA/JUMBF, se conserva
            trozos.append([tipo, trozo])
            if C2PA_CONSERVADO not in r.conservado:
                r.conservado.append(C2PA_CONSERVADO)
        elif tipo == b'XMP ' and tipo_fuente_ia(cuerpo):
            nuevo = xmp_minimo(tipo_fuente_ia(cuerpo))
            if cuerpo != nuevo:
                vistos['XMP (salvo la marca de IA)'] = vistos.get('XMP (salvo la marca de IA)', 0) + 1
            trozos.append([tipo, b'XMP ' + struct.pack('<I', len(nuevo)) + nuevo
                           + (b'\x00' if len(nuevo) & 1 else b'')])
            xmp_ia = True
            if IA_CONSERVADO not in r.conservado:
                r.conservado.append(IA_CONSERVADO)
        else:
            if tipo == b'EXIF':
                info = leer_exif(cuerpo[6:] if cuerpo.startswith(b'Exif\x00\x00') else cuerpo)
                r.detalles_exif.update(info)
                nombre = describir_exif(info)
            elif tipo == b'XMP ':
                nombre = 'XMP'
            elif tipo == b'ICCP':
                nombre = 'Perfil de color ICC'
            elif tipo in (b'C2PA', b'jumb', b'JUMB'):
                nombre = 'C2PA / JUMBF (credenciales de contenido)'
            else:
                nombre = f'Bloque {tipo.decode("latin-1").strip()}'
            vistos[nombre] = vistos.get(nombre, 0) + 1

    if len(data) > fin_riff and data[fin_riff:].strip(b'\x00'):
        vistos['Datos ocultos tras el final de la imagen'] = 1

    # Ajustar los indicadores del bloque VP8X a lo que queda.
    for t in trozos:
        if t[0] == b'VP8X':
            b = bytearray(t[1])
            flags = b[8]
            flags &= ~0x08 & 0xFF            # EXIF
            if not xmp_ia:
                flags &= ~0x04 & 0xFF        # XMP
            if not icc:
                flags &= ~0x20 & 0xFF        # ICC
            b[8] = flags
            t[1] = bytes(b)

    if icc:
        r.conservado.append('Perfil de color ICC')

    cuerpo_riff = b'WEBP' + b''.join(t[1] for t in trozos)
    r.datos = b'RIFF' + struct.pack('<I', len(cuerpo_riff)) + cuerpo_riff
    r.eliminado = [f'{k} ×{v}' if v > 1 else k for k, v in vistos.items()]
    r.huella_imagen = imagen.hexdigest()
    return r


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------

def detectar(data: bytes) -> str:
    if data[:3] == b'\xFF\xD8\xFF':
        return 'jpeg'
    if data.startswith(PNG_FIRMA):
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        raise FormatoNoSoportado('GIF')
    if data[:4] in (b'II*\x00', b'MM\x00*'):
        raise FormatoNoSoportado('TIFF / RAW')
    if data[4:8] == b'ftyp':
        marca = data[8:12].decode('latin-1', 'replace')
        raise FormatoNoSoportado('AVIF' if marca.startswith('avi') else 'HEIC/HEIF')
    if data[:2] == b'BM':
        raise FormatoNoSoportado('BMP')
    raise FormatoNoSoportado('formato desconocido')


LIMPIADORES = {'jpeg': limpiar_jpeg, 'png': limpiar_png, 'webp': limpiar_webp}


def procesar(data: bytes, quitar_icc: bool = False, quitar_orientacion: bool = False) -> Resultado:
    tipo = detectar(data)
    r = LIMPIADORES[tipo](data, quitar_icc, quitar_orientacion)
    # Verificación: el resultado debe volver a leerse, tener exactamente los mismos datos de
    # imagen y no dejar nada más que quitar (limpiarlo otra vez no cambia ni un byte).
    comprobacion = LIMPIADORES[tipo](r.datos, quitar_icc, quitar_orientacion)
    if comprobacion.huella_imagen != r.huella_imagen:
        raise ArchivoDanado('la verificación falló: los datos de imagen cambiarían')
    if comprobacion.eliminado or comprobacion.datos != r.datos:
        raise ArchivoDanado(f'la verificación falló: aún quedan {comprobacion.eliminado}')
    return r


# Extensiones de imagen que se informan como "no soportadas" al recorrer una carpeta;
# cualquier otro archivo de la carpeta (txt, pdf, ...) se ignora sin avisar.
OTRAS_IMAGENES = {'.gif', '.heic', '.heif', '.avif', '.tif', '.tiff', '.bmp', '.dng'}


def listar_entradas(rutas: list[str], recursivo: bool) -> list[str]:
    """Archivos indicados directamente, más las imágenes de las carpetas indicadas."""
    archivos = []

    def de_carpeta(base: str, nombres: list[str]) -> None:
        for x in sorted(nombres):
            ext = os.path.splitext(x)[1].lower()
            if not x.startswith('.') and ext in EXTENSIONES | OTRAS_IMAGENES:
                archivos.append(os.path.join(base, x))

    for ruta in rutas:
        if os.path.isdir(ruta):
            if recursivo:
                for base, subcarpetas, nombres in os.walk(ruta):
                    # No volver a procesar lo que ya se limpió.
                    subcarpetas[:] = [s for s in subcarpetas if s.lower() != CARPETA_POR_DEFECTO]
                    de_carpeta(base, nombres)
            else:
                de_carpeta(ruta, [x for x in os.listdir(ruta) if os.path.isfile(os.path.join(ruta, x))])
        else:
            archivos.append(ruta)
    return archivos


def tam(nbytes: int) -> str:
    return f'{nbytes / 1024:.1f} KB' if nbytes < 1024 * 1024 else f'{nbytes / 1024 / 1024:.2f} MB'


def main() -> int:
    ap = argparse.ArgumentParser(description='Quita metadatos de JPEG, PNG y WebP sin recomprimir.')
    ap.add_argument('entradas', nargs='+', help='Archivos o carpetas')
    ap.add_argument('-o', '--salida', help='Carpeta donde guardar las imágenes limpias '
                    '(por defecto, una subcarpeta "limpias" junto a cada original)')
    ap.add_argument('-r', '--recursivo', action='store_true', help='Incluir subcarpetas')
    ap.add_argument('--sufijo', default='', help='Texto añadido al nombre (p. ej. _limpio)')
    ap.add_argument('--quitar-icc', action='store_true', help='Quitar también el perfil de color')
    ap.add_argument('--quitar-orientacion', action='store_true', help='Quitar también la orientación')
    ap.add_argument('--zip', help='Además, empaquetar las imágenes limpias en este .zip')
    ap.add_argument('--solo-analizar', action='store_true', help='Solo informar, sin escribir nada')
    ap.add_argument('--json', action='store_true', help='Informe en JSON')
    args = ap.parse_args()

    informe = []
    escritos = []
    for ruta in listar_entradas(args.entradas, args.recursivo):
        nombre = os.path.basename(ruta)
        item = {'archivo': nombre}
        try:
            with open(ruta, 'rb') as f:
                data = f.read()
            r = procesar(data, args.quitar_icc, args.quitar_orientacion)
            item.update({
                'estado': 'limpio' if r.eliminado else 'sin metadatos',
                'formato': r.formato,
                'antes': len(data),
                'despues': len(r.datos),
                'eliminado': r.eliminado,
                'conservado': r.conservado,
                'gps': bool(r.detalles_exif.get('gps')),
                'imagen_identica': True,
            })
            if not args.solo_analizar:
                carpeta = args.salida or os.path.join(os.path.dirname(os.path.abspath(ruta)),
                                                      CARPETA_POR_DEFECTO)
                os.makedirs(carpeta, exist_ok=True)
                base, extension = os.path.splitext(nombre)
                destino = os.path.join(carpeta, f'{base}{args.sufijo}{extension}')
                if os.path.abspath(destino) == os.path.abspath(ruta):
                    raise ArchivoDanado('la salida sobrescribiría el original; usa otra carpeta o --sufijo')
                with open(destino, 'wb') as f:
                    f.write(r.datos)
                item['salida'] = destino
                escritos.append(destino)
        except FormatoNoSoportado as e:
            item.update({'estado': 'no soportado', 'motivo': str(e)})
        except ArchivoDanado as e:
            item.update({'estado': 'error', 'motivo': f'archivo dañado o incompleto, no se entrega ({e})'})
        except OSError as e:
            item.update({'estado': 'error', 'motivo': f'no se pudo leer o escribir ({e})'})
        informe.append(item)

    if args.zip and escritos:
        with zipfile.ZipFile(args.zip, 'w', zipfile.ZIP_STORED) as z:
            for ruta in escritos:
                z.write(ruta, os.path.basename(ruta))

    if args.json:
        print(json.dumps({'archivos': informe, 'zip': args.zip if args.zip and escritos else None},
                         ensure_ascii=False, indent=2))
        return 0

    for it in informe:
        print(f'\n== {it["archivo"]}')
        if it['estado'] in ('no soportado', 'error'):
            print(f'   {it["estado"].upper()}: {it.get("motivo", "")}')
            continue
        print(f'   {it["formato"]} · {tam(it["antes"])} → {tam(it["despues"])} · imagen idéntica (sin recomprimir)')
        if it['eliminado']:
            for e in it['eliminado']:
                print(f'   - quitado: {e}')
        else:
            print('   - no tenía metadatos que quitar')
        for c in it['conservado']:
            print(f'   + conservado: {c}')
        if it.get('salida'):
            print(f'   → {it["salida"]}')
    totales = {s: sum(1 for i in informe if i['estado'] == s)
               for s in ('limpio', 'sin metadatos', 'no soportado', 'error')}
    print(f'\nResumen: {totales["limpio"]} limpiadas, {totales["sin metadatos"]} ya estaban limpias, '
          f'{totales["no soportado"]} no soportadas, {totales["error"]} con error.')
    if args.zip and escritos:
        print(f'ZIP: {args.zip}')
    return 0


def con_pausa() -> int:
    """Modo arrastrar y soltar: muestra cualquier error y espera antes de cerrar la ventana."""
    sys.argv.remove('--pausa')
    try:
        if len(sys.argv) == 1:
            print('Arrastra una o varias fotos (JPEG, PNG o WebP) o una carpeta encima de\n'
                  '"Limpiar metadatos". Las copias limpias se guardan en una subcarpeta\n'
                  '"limpias" junto a cada original.')
            codigo = 0
        else:
            if '-r' not in sys.argv:
                sys.argv.insert(1, '-r')
            codigo = main()
    except SystemExit as e:
        codigo = e.code if isinstance(e.code, int) else 1
    except Exception:
        import traceback
        traceback.print_exc()
        codigo = 1
    try:
        input('\nPulsa Enter para cerrar...')
    except (EOFError, KeyboardInterrupt):
        pass
    return codigo


if __name__ == '__main__':
    sys.exit(con_pausa() if '--pausa' in sys.argv else main())
