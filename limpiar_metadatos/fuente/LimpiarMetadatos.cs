// Limpiar metadatos: quita los metadatos ocultos de fotos JPEG, PNG y WebP sin recomprimir.
//
// Se elimina: EXIF (cámara, fecha, GPS...), XMP, IPTC/Photoshop, comentarios, miniaturas,
// textos de PNG y datos pegados tras el final de la imagen.
// Se conserva: perfil de color ICC, orientación, y las marcas que indican que una imagen está
// hecha con IA (credenciales C2PA/JUMBF y la etiqueta IPTC DigitalSourceType del XMP).
// Los datos de imagen se copian byte a byte y cada resultado se verifica antes de guardarlo.
// Las copias limpias van a una subcarpeta "limpias" junto a cada original; el original no se toca.
//
// Compilar (no hace falta instalar nada, viene con Windows):
//   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe /codepage:65001
//     /out:"Limpiar metadatos.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll LimpiarMetadatos.cs
// Con /define:CONSOLA /target:exe sale una versión de consola para pruebas.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Limpiar metadatos")]
[assembly: System.Reflection.AssemblyProduct("Limpiar metadatos")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]

namespace LimpiarMetadatos
{
    class ArchivoDanado : Exception { public ArchivoDanado(string m) : base(m) { } }
    class NoSoportado : Exception { public NoSoportado(string m) : base(m) { } }

    class Resultado
    {
        public string Formato;
        public byte[] Datos;
        public List<string> Eliminado = new List<string>();
        public List<string> Conservado = new List<string>();
        public bool Gps;
        public string Huella;
    }

    class Contador
    {
        readonly List<string> orden = new List<string>();
        readonly Dictionary<string, int> n = new Dictionary<string, int>();
        public void Add(string k)
        {
            if (!n.ContainsKey(k)) { n[k] = 0; orden.Add(k); }
            n[k]++;
        }
        public List<string> Lista()
        {
            var l = new List<string>();
            foreach (var k in orden) l.Add(n[k] > 1 ? k + " ×" + n[k] : k);
            return l;
        }
    }

    class Trozo
    {
        public string Tipo; public byte[] Bytes;
        public Trozo(string t, byte[] b) { Tipo = t; Bytes = b; }
    }

    class ExifInfo
    {
        public int Entradas = -1, Orientacion;
        public string Marca, Modelo, Fecha, Software, Autor;
        public bool Gps;
    }

    static class Limpiador
    {
        public const string C2PA_CONS = "Credenciales de contenido C2PA (marca de origen/IA)";
        public const string IA_CONS = "Etiqueta DigitalSourceType del XMP (marca de IA)";
        static readonly Encoding Latin1 = Encoding.GetEncoding(28591);
        static readonly Regex FuenteIA = new Regex(
            "digitalsourcetype/(trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|algorithmicMedia|compositeSynthetic)",
            RegexOptions.IgnoreCase);

        // ------------------------------------------------------------ utilidades de bytes
        static int BE16(byte[] d, int p) { return (d[p] << 8) | d[p + 1]; }
        static long BE32(byte[] d, int p) { return ((long)d[p] << 24) | ((long)d[p + 1] << 16) | ((long)d[p + 2] << 8) | d[p + 3]; }
        static long LE32(byte[] d, int p) { return ((long)d[p + 3] << 24) | ((long)d[p + 2] << 16) | ((long)d[p + 1] << 8) | d[p]; }
        static int U16(byte[] t, int p, bool le) { return le ? (t[p] | (t[p + 1] << 8)) : BE16(t, p); }
        static long U32(byte[] t, int p, bool le) { return le ? LE32(t, p) : BE32(t, p); }
        static byte[] PBE16(int v) { return new byte[] { (byte)(v >> 8), (byte)v }; }
        static byte[] PBE32(long v) { return new byte[] { (byte)(v >> 24), (byte)(v >> 16), (byte)(v >> 8), (byte)v }; }
        static byte[] PLE32(long v) { return new byte[] { (byte)v, (byte)(v >> 8), (byte)(v >> 16), (byte)(v >> 24) }; }
        static byte[] B(string s) { return Latin1.GetBytes(s); }
        static string S(byte[] d, int off, int len) { return Latin1.GetString(d, off, len); }

        static byte[] Sub(byte[] d, int off, int len)
        {
            if (off > d.Length) off = d.Length;
            if (len < 0) len = 0;
            if (off + len > d.Length) len = d.Length - off;
            var r = new byte[len];
            Buffer.BlockCopy(d, off, r, 0, len);
            return r;
        }

        static byte[] Cat(params byte[][] partes)
        {
            var ms = new MemoryStream();
            foreach (var p in partes) ms.Write(p, 0, p.Length);
            return ms.ToArray();
        }

        static bool Empieza(byte[] d, int off, int len, string prefijo)
        {
            if (len < prefijo.Length || off + prefijo.Length > d.Length) return false;
            for (int i = 0; i < prefijo.Length; i++) if (d[off + i] != (byte)prefijo[i]) return false;
            return true;
        }

        static bool Igual(byte[] d, int off, int len, byte[] b)
        {
            if (len != b.Length) return false;
            for (int i = 0; i < len; i++) if (d[off + i] != b[i]) return false;
            return true;
        }

        static bool TodoCeros(byte[] d, int desde)
        {
            for (int i = desde; i < d.Length; i++) if (d[i] != 0) return false;
            return true;
        }

        static void Seg(Stream s, int marcador, byte[] d, int pos, int lon)
        {
            s.WriteByte(0xFF); s.WriteByte((byte)marcador); s.Write(d, pos, lon);
        }

        static void W(Stream s, byte[] b) { s.Write(b, 0, b.Length); }

        static void UnaVez(List<string> l, string x) { if (!l.Contains(x)) l.Add(x); }

        static uint[] tablaCrc;
        static uint Crc32(byte[] b)
        {
            if (tablaCrc == null)
            {
                var t = new uint[256];
                for (uint i = 0; i < 256; i++)
                {
                    uint c = i;
                    for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                    t[i] = c;
                }
                tablaCrc = t;
            }
            uint crc = 0xFFFFFFFFu;
            foreach (var x in b) crc = tablaCrc[(crc ^ x) & 0xFF] ^ (crc >> 8);
            return crc ^ 0xFFFFFFFFu;
        }

        static string Huella(MemoryStream ms)
        {
            using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(ms.ToArray()));
        }

        // ------------------------------------------------------------ marcas de IA
        static string TipoFuenteIA(byte[] d, int off, int len)
        {
            var m = FuenteIA.Match(S(d, off, len));
            return m.Success ? m.Groups[1].Value : null;
        }

        static byte[] XmpMinimo(string fuente)
        {
            return Encoding.UTF8.GetBytes(
                "<?xpacket begin=\"\uFEFF\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>" +
                "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\">" +
                "<rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">" +
                "<rdf:Description rdf:about=\"\" " +
                "xmlns:Iptc4xmpExt=\"http://iptc.org/std/Iptc4xmpExt/2008-02-29/\" " +
                "Iptc4xmpExt:DigitalSourceType=\"http://cv.iptc.org/newscodes/digitalsourcetype/" + fuente + "\"/>" +
                "</rdf:RDF></x:xmpmeta><?xpacket end=\"r\"?>");
        }

        // ------------------------------------------------------------ EXIF
        static ExifInfo LeerExif(byte[] t)
        {
            var info = new ExifInfo();
            try
            {
                bool le;
                if (t.Length < 8) return info;
                if (t[0] == 'I' && t[1] == 'I') le = true;
                else if (t[0] == 'M' && t[1] == 'M') le = false;
                else return info;
                if (U16(t, 2, le) != 42) return info;
                int ifd = (int)U32(t, 4, le);
                int n = U16(t, ifd, le);
                info.Entradas = n;
                for (int i = 0; i < Math.Min(n, 500); i++)
                {
                    int p = ifd + 2 + i * 12;
                    int tag = U16(t, p, le), tipo = U16(t, p + 2, le);
                    long cuenta = U32(t, p + 4, le);
                    if (tag == 0x0112 && tipo == 3) info.Orientacion = U16(t, p + 8, le);
                    else if (tag == 0x010F) info.Marca = Texto(t, p, tipo, cuenta, le);
                    else if (tag == 0x0110) info.Modelo = Texto(t, p, tipo, cuenta, le);
                    else if (tag == 0x0132) info.Fecha = Texto(t, p, tipo, cuenta, le);
                    else if (tag == 0x0131) info.Software = Texto(t, p, tipo, cuenta, le);
                    else if (tag == 0x013B) info.Autor = Texto(t, p, tipo, cuenta, le);
                    else if (tag == 0x8825) info.Gps = true;
                }
            }
            catch (IndexOutOfRangeException) { }
            catch (ArgumentException) { }
            return info;
        }

        static string Texto(byte[] t, int p, int tipo, long cuenta, bool le)
        {
            if (tipo != 2) return null;
            int off, len;
            if (cuenta <= 4) { off = p + 8; len = (int)cuenta; }
            else { off = (int)U32(t, p + 8, le); len = (int)Math.Min(cuenta, 200); }
            byte[] raw = Sub(t, off, len);
            string s = Encoding.UTF8.GetString(raw);
            int z = s.IndexOf('\0');
            if (z >= 0) s = s.Substring(0, z);
            s = s.Trim();
            return s.Length == 0 ? null : s;
        }

        static string DescribirExif(ExifInfo i)
        {
            var partes = new List<string>();
            string camara = ((i.Marca ?? "") + " " + (i.Modelo ?? "")).Trim();
            if (camara.Length > 0) partes.Add("cámara: " + camara);
            if (i.Fecha != null) partes.Add("fecha: " + i.Fecha);
            if (i.Software != null) partes.Add("software: " + i.Software);
            if (i.Autor != null) partes.Add("autor: " + i.Autor);
            if (i.Gps) partes.Add("UBICACIÓN GPS");
            return "EXIF" + (partes.Count > 0 ? " (" + string.Join(", ", partes.ToArray()) + ")" : "");
        }

        static byte[] ExifSoloOrientacion(int o)
        {
            return Cat(B("Exif\0\0MM\0*"), PBE32(8), PBE16(1), PBE16(0x0112), PBE16(3), PBE32(1),
                       PBE16(o), PBE16(0), PBE32(0));
        }

        // ------------------------------------------------------------ JPEG
        static readonly HashSet<int> SOF = new HashSet<int>
            { 0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF };

        static Resultado Jpeg(byte[] d)
        {
            if (d.Length < 2 || d[0] != 0xFF || d[1] != 0xD8) throw new ArchivoDanado("no empieza como un JPEG");
            var r = new Resultado { Formato = "JPEG" };
            var salida = new MemoryStream();
            salida.WriteByte(0xFF); salida.WriteByte(0xD8);
            var imagen = new MemoryStream();
            var elim = new Contador();
            int orientacion = 0, pos = 2, n = d.Length;
            bool icc = false, fin = false;
            long insertarEn = -1;

            while (pos < n)
            {
                if (d[pos] != 0xFF) throw new ArchivoDanado("se esperaba un marcador en el byte " + pos);
                while (pos < n && d[pos] == 0xFF) pos++;
                if (pos >= n) break;
                int m = d[pos];
                pos++;

                if (m == 0xD9) { salida.WriteByte(0xFF); salida.WriteByte(0xD9); fin = true; break; }
                if (m == 0x01 || (m >= 0xD0 && m <= 0xD7)) { salida.WriteByte(0xFF); salida.WriteByte((byte)m); continue; }

                if (pos + 2 > n) throw new ArchivoDanado("segmento truncado");
                int lon = BE16(d, pos);
                if (lon < 2 || pos + lon > n) throw new ArchivoDanado("longitud de segmento no válida");
                int cOff = pos + 2, cLen = lon - 2, sPos = pos;
                pos += lon;

                if (m == 0xE0)
                {
                    if (Empieza(d, cOff, cLen, "JFIF\0"))
                    {
                        if (cLen >= 14)
                        {
                            if (cLen > 14) elim.Add("Miniatura JFIF");
                            W(salida, new byte[] { 0xFF, 0xE0, 0x00, 0x10 });
                            salida.Write(d, cOff, 12);
                            salida.WriteByte(0); salida.WriteByte(0);
                        }
                        else Seg(salida, m, d, sPos, lon);
                        if (insertarEn < 0) insertarEn = salida.Length;
                    }
                    else elim.Add(Empieza(d, cOff, cLen, "JFXX") ? "Extensión JFIF (JFXX/miniatura)" : "APP0 desconocido");
                }
                else if (m == 0xE1)
                {
                    if (Empieza(d, cOff, cLen, "Exif\0\0"))
                    {
                        var info = LeerExif(Sub(d, cOff + 6, cLen - 6));
                        if (info.Gps) r.Gps = true;
                        if (info.Orientacion > 0) orientacion = info.Orientacion;
                        if (!(info.Entradas == 1 && info.Orientacion > 0)) elim.Add(DescribirExif(info));
                    }
                    else if (Empieza(d, cOff, cLen, "http://ns.adobe.com/xap/1.0/"))
                    {
                        string f = TipoFuenteIA(d, cOff, cLen);
                        if (f != null)
                        {
                            byte[] minimo = Cat(B("http://ns.adobe.com/xap/1.0/\0"), XmpMinimo(f));
                            if (!Igual(d, cOff, cLen, minimo)) elim.Add("XMP (salvo la marca de IA)");
                            W(salida, new byte[] { 0xFF, 0xE1 }); W(salida, PBE16(minimo.Length + 2)); W(salida, minimo);
                            UnaVez(r.Conservado, IA_CONS);
                        }
                        else elim.Add("XMP");
                    }
                    else if (Empieza(d, cOff, cLen, "http://ns.adobe.com/xmp/extension/")) elim.Add("XMP extendido");
                    else elim.Add("APP1 desconocido");
                }
                else if (m == 0xE2)
                {
                    if (Empieza(d, cOff, cLen, "ICC_PROFILE\0")) { Seg(salida, m, d, sPos, lon); icc = true; }
                    else if (Empieza(d, cOff, cLen, "MPF\0")) elim.Add("MPF (imágenes secundarias)");
                    else elim.Add("APP2 (FlashPix u otros)");
                }
                else if (m == 0xED) elim.Add("IPTC / Photoshop");
                else if (m == 0xEB) { Seg(salida, m, d, sPos, lon); UnaVez(r.Conservado, C2PA_CONS); }
                else if (m == 0xEE)
                {
                    if (Empieza(d, cOff, cLen, "Adobe")) Seg(salida, m, d, sPos, lon);
                    else elim.Add("APP14 desconocido");
                }
                else if (m >= 0xE3 && m <= 0xEF) elim.Add("APP" + (m - 0xE0) + " (datos de fabricante)");
                else if (m == 0xFE) elim.Add("Comentario");
                else if (m == 0xDA)
                {
                    Seg(salida, m, d, sPos, lon); Seg(imagen, m, d, sPos, lon);
                    int inicio = pos;
                    while (pos < n)
                    {
                        if (d[pos] == 0xFF && pos + 1 < n)
                        {
                            int sig = d[pos + 1];
                            if (sig == 0x00 || (sig >= 0xD0 && sig <= 0xD7) || sig == 0xFF) { pos += sig != 0xFF ? 2 : 1; continue; }
                            break;
                        }
                        pos++;
                    }
                    salida.Write(d, inicio, pos - inicio);
                    imagen.Write(d, inicio, pos - inicio);
                }
                else
                {
                    Seg(salida, m, d, sPos, lon);
                    if (SOF.Contains(m) || m == 0xDB || m == 0xC4 || m == 0xDD || m == 0xCC) Seg(imagen, m, d, sPos, lon);
                }
            }

            if (!fin) throw new ArchivoDanado("falta el marcador de fin de imagen (archivo incompleto)");
            if (pos < n && !TodoCeros(d, pos)) elim.Add("Datos ocultos tras el final de la imagen");

            byte[] datos = salida.ToArray();
            if (orientacion > 1)
            {
                byte[] bloque = ExifSoloOrientacion(orientacion);
                byte[] seg = Cat(new byte[] { 0xFF, 0xE1 }, PBE16(bloque.Length + 2), bloque);
                int donde = insertarEn >= 0 ? (int)insertarEn : 2;
                datos = Cat(Sub(datos, 0, donde), seg, Sub(datos, donde, datos.Length - donde));
                r.Conservado.Add("Orientación (" + orientacion + "), para que no salga girada");
            }
            if (icc) r.Conservado.Add("Perfil de color ICC");
            r.Eliminado = elim.Lista();
            r.Datos = datos;
            r.Huella = Huella(imagen);
            return r;
        }

        // ------------------------------------------------------------ PNG
        static readonly byte[] PNG_FIRMA = { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A };
        static readonly HashSet<string> PNG_CONSERVAR = new HashSet<string> {
            "IHDR", "PLTE", "IDAT", "IEND", "tRNS", "gAMA", "cHRM", "sRGB", "sBIT", "bKGD", "pHYs",
            "acTL", "fcTL", "fdAT", "cICP", "mDCv", "cLLi" };
        static readonly HashSet<string> PNG_IMAGEN = new HashSet<string> { "IHDR", "PLTE", "IDAT", "fdAT", "tRNS" };
        static readonly Dictionary<string, string> PNG_NOMBRES = new Dictionary<string, string> {
            { "tEXt", "Texto (tEXt)" }, { "zTXt", "Texto comprimido (zTXt)" }, { "iTXt", "Texto internacional (iTXt)" },
            { "eXIf", "EXIF" }, { "tIME", "Fecha de modificación (tIME)" }, { "hIST", "Histograma" },
            { "sPLT", "Paleta sugerida" }, { "oFFs", "Desplazamiento" }, { "pCAL", "Calibración" },
            { "sCAL", "Escala física" }, { "iDOT", "Datos de Apple (iDOT)" } };

        static bool EsFirmaPng(byte[] d)
        {
            if (d.Length < 8) return false;
            for (int i = 0; i < 8; i++) if (d[i] != PNG_FIRMA[i]) return false;
            return true;
        }

        static Resultado Png(byte[] d)
        {
            if (!EsFirmaPng(d)) throw new ArchivoDanado("no empieza como un PNG");
            var r = new Resultado { Formato = "PNG" };
            var salida = new MemoryStream();
            W(salida, PNG_FIRMA);
            var imagen = new MemoryStream();
            var vistos = new Contador();
            int pos = 8, n = d.Length;
            bool fin = false;

            while (pos + 8 <= n)
            {
                long lon = BE32(d, pos);
                string tipo = S(d, pos + 4, 4);
                long total = 12 + lon;
                if (pos + total > n) throw new ArchivoDanado("bloque " + tipo + " truncado");
                int bOff = pos, bLen = (int)total, cOff = pos + 8, cLen = (int)lon;
                pos += (int)total;

                bool esXmp = tipo == "iTXt" && Empieza(d, cOff, cLen, "XML:com.adobe.xmp\0");
                string fuente = esXmp ? TipoFuenteIA(d, cOff, cLen) : null;

                if (PNG_CONSERVAR.Contains(tipo) || tipo == "iCCP")
                {
                    salida.Write(d, bOff, bLen);
                    if (PNG_IMAGEN.Contains(tipo)) imagen.Write(d, bOff, bLen);
                    if (tipo == "iCCP") r.Conservado.Add("Perfil de color ICC");
                }
                else if (tipo == "caBX")
                {
                    salida.Write(d, bOff, bLen);
                    UnaVez(r.Conservado, C2PA_CONS);
                }
                else if (fuente != null)
                {
                    byte[] nuevo = Cat(B("XML:com.adobe.xmp\0\0\0\0\0"), XmpMinimo(fuente));
                    if (!Igual(d, cOff, cLen, nuevo)) vistos.Add("XMP (salvo la marca de IA)");
                    W(salida, PBE32(nuevo.Length)); W(salida, B("iTXt")); W(salida, nuevo);
                    W(salida, PBE32(Crc32(Cat(B("iTXt"), nuevo))));
                    UnaVez(r.Conservado, IA_CONS);
                }
                else if ((d[bOff + 4] & 0x20) == 0)
                {
                    salida.Write(d, bOff, bLen);
                    imagen.Write(d, bOff, bLen);
                }
                else
                {
                    string nombre;
                    if (!PNG_NOMBRES.TryGetValue(tipo, out nombre)) nombre = "Bloque " + tipo;
                    if (esXmp) nombre = "XMP";
                    else if (tipo == "tEXt" || tipo == "zTXt" || tipo == "iTXt")
                    {
                        string clave = S(d, cOff, cLen);
                        int z = clave.IndexOf('\0');
                        if (z >= 0) clave = clave.Substring(0, z);
                        if (clave.Length > 40) clave = clave.Substring(0, 40);
                        nombre = nombre + ": \"" + clave + "\"";
                    }
                    else if (tipo == "eXIf")
                    {
                        var info = LeerExif(Sub(d, cOff, cLen));
                        if (info.Gps) r.Gps = true;
                        nombre = DescribirExif(info);
                    }
                    vistos.Add(nombre);
                }

                if (tipo == "IEND") { fin = true; break; }
            }

            if (!fin) throw new ArchivoDanado("falta el bloque IEND (archivo incompleto)");
            if (pos < n && !TodoCeros(d, pos)) vistos.Add("Datos ocultos tras el final de la imagen");
            r.Eliminado = vistos.Lista();
            r.Datos = salida.ToArray();
            r.Huella = Huella(imagen);
            return r;
        }

        // ------------------------------------------------------------ WebP
        static readonly HashSet<string> WEBP_CONSERVAR = new HashSet<string> { "VP8 ", "VP8L", "VP8X", "ALPH", "ANIM", "ANMF" };

        static Resultado Webp(byte[] d)
        {
            if (d.Length < 12 || S(d, 0, 4) != "RIFF" || S(d, 8, 4) != "WEBP") throw new ArchivoDanado("no es un WebP válido");
            var r = new Resultado { Formato = "WebP" };
            long tamRiff = LE32(d, 4);
            int finRiff = (int)Math.Min((long)d.Length, 8L + tamRiff);
            var trozos = new List<Trozo>();
            var vistos = new Contador();
            var imagen = new MemoryStream();
            bool icc = false, xmpIa = false;
            int pos = 12;

            while (pos + 8 <= finRiff)
            {
                string tipo = S(d, pos, 4);
                long lon = LE32(d, pos + 4);
                long total = 8 + lon + (lon & 1);
                if (pos + 8 + lon > d.Length) throw new ArchivoDanado("bloque " + tipo + " truncado");
                byte[] trozo = Sub(d, pos, (int)(8 + lon));
                if ((lon & 1) != 0) trozo = Cat(trozo, new byte[] { 0 });
                int cOff = pos + 8, cLen = (int)lon;
                pos += (int)total;

                if (WEBP_CONSERVAR.Contains(tipo))
                {
                    trozos.Add(new Trozo(tipo, trozo));
                    if (tipo != "VP8X") W(imagen, trozo);
                }
                else if (tipo == "ICCP") { trozos.Add(new Trozo(tipo, trozo)); icc = true; }
                else if (tipo == "C2PA" || tipo == "jumb" || tipo == "JUMB")
                {
                    trozos.Add(new Trozo(tipo, trozo));
                    UnaVez(r.Conservado, C2PA_CONS);
                }
                else if (tipo == "XMP " && TipoFuenteIA(d, cOff, cLen) != null)
                {
                    byte[] nuevo = XmpMinimo(TipoFuenteIA(d, cOff, cLen));
                    if (!Igual(d, cOff, cLen, nuevo)) vistos.Add("XMP (salvo la marca de IA)");
                    byte[] t = Cat(B("XMP "), PLE32(nuevo.Length), nuevo);
                    if ((nuevo.Length & 1) != 0) t = Cat(t, new byte[] { 0 });
                    trozos.Add(new Trozo(tipo, t));
                    xmpIa = true;
                    UnaVez(r.Conservado, IA_CONS);
                }
                else
                {
                    string nombre;
                    if (tipo == "EXIF")
                    {
                        var info = LeerExif(Empieza(d, cOff, cLen, "Exif\0\0") ? Sub(d, cOff + 6, cLen - 6) : Sub(d, cOff, cLen));
                        if (info.Gps) r.Gps = true;
                        nombre = DescribirExif(info);
                    }
                    else if (tipo == "XMP ") nombre = "XMP";
                    else nombre = "Bloque " + tipo.Trim();
                    vistos.Add(nombre);
                }
            }

            if (d.Length > finRiff && !TodoCeros(d, finRiff)) vistos.Add("Datos ocultos tras el final de la imagen");

            foreach (var t in trozos)
            {
                if (t.Tipo != "VP8X") continue;
                byte[] b = (byte[])t.Bytes.Clone();
                int flags = b[8];
                flags &= ~0x08;                    // EXIF
                if (!xmpIa) flags &= ~0x04;        // XMP
                if (!icc) flags &= ~0x20;          // ICC
                b[8] = (byte)flags;
                t.Bytes = b;
            }
            if (icc) r.Conservado.Add("Perfil de color ICC");

            var cuerpo = new MemoryStream();
            W(cuerpo, B("WEBP"));
            foreach (var t in trozos) W(cuerpo, t.Bytes);
            r.Datos = Cat(B("RIFF"), PLE32(cuerpo.Length), cuerpo.ToArray());
            r.Eliminado = vistos.Lista();
            r.Huella = Huella(imagen);
            return r;
        }

        // ------------------------------------------------------------ orquestación
        static string Detectar(byte[] d)
        {
            if (d.Length >= 3 && d[0] == 0xFF && d[1] == 0xD8 && d[2] == 0xFF) return "jpeg";
            if (EsFirmaPng(d)) return "png";
            if (d.Length >= 12 && S(d, 0, 4) == "RIFF" && S(d, 8, 4) == "WEBP") return "webp";
            if (d.Length >= 6 && (S(d, 0, 6) == "GIF87a" || S(d, 0, 6) == "GIF89a")) throw new NoSoportado("GIF");
            if (d.Length >= 4 && (S(d, 0, 4) == "II*\0" || S(d, 0, 4) == "MM\0*")) throw new NoSoportado("TIFF / RAW");
            if (d.Length >= 12 && S(d, 4, 4) == "ftyp") throw new NoSoportado(S(d, 8, 3) == "avi" ? "AVIF" : "HEIC/HEIF");
            if (d.Length >= 2 && S(d, 0, 2) == "BM") throw new NoSoportado("BMP");
            throw new NoSoportado("formato desconocido");
        }

        static Resultado Uno(string tipo, byte[] d)
        {
            if (tipo == "jpeg") return Jpeg(d);
            if (tipo == "png") return Png(d);
            return Webp(d);
        }

        public static Resultado Procesar(byte[] d)
        {
            string tipo = Detectar(d);
            var r = Uno(tipo, d);
            // Verificación: el resultado se vuelve a leer, los datos de imagen deben ser idénticos
            // y limpiarlo otra vez no debe cambiar ni un byte.
            var c = Uno(tipo, r.Datos);
            if (c.Huella != r.Huella) throw new ArchivoDanado("la verificación falló: los datos de imagen cambiarían");
            if (c.Eliminado.Count > 0 || !Igual(c.Datos, 0, c.Datos.Length, r.Datos))
                throw new ArchivoDanado("la verificación falló: aún quedan " + string.Join(", ", c.Eliminado.ToArray()));
            return r;
        }

        // ------------------------------------------------------------ archivos
        public const string CARPETA = "limpias";
        static readonly HashSet<string> EXTENSIONES = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            { ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp" };
        static readonly HashSet<string> OTRAS = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            { ".gif", ".heic", ".heif", ".avif", ".tif", ".tiff", ".bmp", ".dng" };

        public static List<string> Listar(IEnumerable<string> rutas)
        {
            var archivos = new List<string>();
            foreach (var ruta in rutas)
            {
                if (Directory.Exists(ruta)) DeCarpeta(ruta, archivos);
                else archivos.Add(ruta);
            }
            return archivos;
        }

        static void DeCarpeta(string carpeta, List<string> archivos)
        {
            string[] files, dirs;
            try { files = Directory.GetFiles(carpeta); dirs = Directory.GetDirectories(carpeta); }
            catch (Exception) { return; }
            Array.Sort(files, StringComparer.OrdinalIgnoreCase);
            Array.Sort(dirs, StringComparer.OrdinalIgnoreCase);
            foreach (var f in files)
            {
                string nombre = Path.GetFileName(f), ext = Path.GetExtension(f);
                if (!nombre.StartsWith(".") && (EXTENSIONES.Contains(ext) || OTRAS.Contains(ext))) archivos.Add(f);
            }
            foreach (var sub in dirs)
                if (!string.Equals(Path.GetFileName(sub), CARPETA, StringComparison.OrdinalIgnoreCase))
                    DeCarpeta(sub, archivos);
        }

        public static string Tam(long b)
        {
            return b < 1024 * 1024 ? string.Format("{0:0.0} KB", b / 1024.0) : string.Format("{0:0.00} MB", b / 1048576.0);
        }

        // Procesa un archivo y devuelve el informe. estado: 0 limpiada, 1 ya limpia, 2 no soportada, 3 error.
        public static string Archivo(string ruta, out int estado, out string carpetaSalida)
        {
            var sb = new StringBuilder();
            string nombre = Path.GetFileName(ruta);
            carpetaSalida = null;
            sb.AppendLine("== " + nombre);
            try
            {
                byte[] data = File.ReadAllBytes(ruta);
                var r = Procesar(data);
                string carpeta = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(ruta)), CARPETA);
                string destino = Path.Combine(carpeta, nombre);
                if (string.Equals(Path.GetFullPath(destino), Path.GetFullPath(ruta), StringComparison.OrdinalIgnoreCase))
                    throw new ArchivoDanado("la salida sobrescribiría el original");
                Directory.CreateDirectory(carpeta);
                File.WriteAllBytes(destino, r.Datos);
                carpetaSalida = carpeta;
                estado = r.Eliminado.Count > 0 ? 0 : 1;

                sb.AppendLine("   " + r.Formato + " · " + Tam(data.Length) + " → " + Tam(r.Datos.Length) + " · imagen idéntica (sin recomprimir)");
                if (r.Eliminado.Count > 0) foreach (var e in r.Eliminado) sb.AppendLine("   - quitado: " + e);
                else sb.AppendLine("   - no tenía metadatos que quitar");
                foreach (var c in r.Conservado) sb.AppendLine("   + conservado: " + c);
                sb.AppendLine("   → " + destino);
            }
            catch (NoSoportado e)
            {
                estado = 2;
                sb.AppendLine("   NO SOPORTADO: " + e.Message + " (solo JPEG, PNG y WebP)");
            }
            catch (ArchivoDanado e)
            {
                estado = 3;
                sb.AppendLine("   ERROR: archivo dañado o incompleto, no se guarda (" + e.Message + ")");
            }
            catch (Exception e)
            {
                estado = 3;
                sb.AppendLine("   ERROR: no se pudo leer o guardar (" + e.Message + ")");
            }
            return sb.ToString();
        }

        public static string Resumen(int[] t)
        {
            return "Resumen: " + t[0] + " limpiadas, " + t[1] + " ya estaban limpias, " + t[2] + " no soportadas, " + t[3] + " con error.";
        }
    }

#if CONSOLA
    static class Programa
    {
        static int Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            var t = new int[4];
            foreach (var f in Limpiador.Listar(args))
            {
                int estado; string carpeta;
                Console.WriteLine(Limpiador.Archivo(f, out estado, out carpeta));
                t[estado]++;
            }
            Console.WriteLine(Limpiador.Resumen(t));
            return 0;
        }
    }
#else
    class Ventana : Form
    {
        readonly Label zona;
        readonly TextBox log;
        readonly Button bFotos, bCarpeta, bAbrir;
        string ultimaCarpeta;
        bool ocupado;
        const string TEXTO_ZONA = "Arrastra aquí fotos o carpetas\r\n(JPEG, PNG o WebP)";

        public Ventana(string[] args)
        {
            Text = "Limpiar metadatos";
            Font = new Font("Segoe UI", 10f);
            ClientSize = new Size(760, 560);
            MinimumSize = new Size(520, 400);
            StartPosition = FormStartPosition.CenterScreen;
            AllowDrop = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            zona = new Label
            {
                Text = TEXTO_ZONA,
                Dock = DockStyle.Top,
                Height = 130,
                TextAlign = ContentAlignment.MiddleCenter,
                BorderStyle = BorderStyle.FixedSingle,
                BackColor = Color.FromArgb(232, 241, 255),
                ForeColor = Color.FromArgb(30, 60, 120),
                Font = new Font("Segoe UI", 15f, FontStyle.Bold),
                AllowDrop = true,
                Cursor = Cursors.Hand
            };
            zona.Click += delegate { ElegirFotos(); };

            var barra = new FlowLayoutPanel { Dock = DockStyle.Top, Height = 48, Padding = new Padding(6, 8, 6, 4) };
            bFotos = new Button { Text = "Elegir fotos…", AutoSize = true };
            bCarpeta = new Button { Text = "Elegir carpeta…", AutoSize = true };
            bAbrir = new Button { Text = "Abrir carpeta \"limpias\"", AutoSize = true, Enabled = false };
            bFotos.Click += delegate { ElegirFotos(); };
            bCarpeta.Click += delegate { ElegirCarpeta(); };
            bAbrir.Click += delegate
            {
                if (ultimaCarpeta != null && Directory.Exists(ultimaCarpeta))
                    System.Diagnostics.Process.Start("explorer.exe", "\"" + ultimaCarpeta + "\"");
            };
            barra.Controls.Add(bFotos); barra.Controls.Add(bCarpeta); barra.Controls.Add(bAbrir);

            log = new TextBox
            {
                Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill,
                Font = new Font("Consolas", 9.5f), BackColor = Color.White, AllowDrop = true, WordWrap = true
            };
            log.Text = "Las copias limpias se guardan en una subcarpeta \"limpias\" junto a cada foto.\r\n" +
                       "Los originales no se tocan. Se quita: ubicación GPS, móvil/cámara, fecha, autor,\r\n" +
                       "XMP, IPTC, comentarios y miniaturas. La imagen queda idéntica.\r\n" +
                       "Se conservan el perfil de color, la orientación y las marcas de contenido IA (C2PA).\r\n";

            Controls.Add(log);
            Controls.Add(barra);
            Controls.Add(zona);

            foreach (Control c in new Control[] { this, zona, log })
            {
                c.DragEnter += AlEntrar;
                c.DragDrop += AlSoltar;
            }

            if (args.Length > 0) Shown += delegate { Procesar(args); };
        }

        void AlEntrar(object s, DragEventArgs e)
        {
            e.Effect = !ocupado && e.Data.GetDataPresent(DataFormats.FileDrop) ? DragDropEffects.Copy : DragDropEffects.None;
        }

        void AlSoltar(object s, DragEventArgs e)
        {
            var rutas = e.Data.GetData(DataFormats.FileDrop) as string[];
            if (rutas != null && rutas.Length > 0) Procesar(rutas);
            else Escribir("\r\nNo llegó ningún archivo. Si las fotos están en el móvil, cópialas primero a una carpeta del PC.\r\n");
        }

        void ElegirFotos()
        {
            if (ocupado) return;
            using (var dlg = new OpenFileDialog
            {
                Multiselect = true, Title = "Elige las fotos",
                Filter = "Imágenes (JPEG, PNG, WebP)|*.jpg;*.jpeg;*.jpe;*.jfif;*.png;*.webp|Todos los archivos|*.*"
            })
                if (dlg.ShowDialog(this) == DialogResult.OK) Procesar(dlg.FileNames);
        }

        void ElegirCarpeta()
        {
            if (ocupado) return;
            using (var dlg = new FolderBrowserDialog { Description = "Elige la carpeta (se incluyen sus subcarpetas)" })
                if (dlg.ShowDialog(this) == DialogResult.OK) Procesar(new[] { dlg.SelectedPath });
        }

        void Escribir(string texto)
        {
            log.AppendText(texto.Replace("\r\n", "\n").Replace("\n", "\r\n"));
        }

        void Procesar(string[] rutas)
        {
            if (ocupado) return;
            ocupado = true;
            bFotos.Enabled = bCarpeta.Enabled = false;
            zona.Text = "Limpiando…";
            log.Clear();
            ThreadPool.QueueUserWorkItem(delegate
            {
                var t = new int[4];
                string ultima = null;
                try
                {
                    var archivos = Limpiador.Listar(rutas);
                    if (archivos.Count == 0)
                        BeginInvoke(new Action(() => Escribir("No se encontraron fotos JPEG, PNG o WebP en lo que soltaste.\r\n")));
                    int i = 0;
                    foreach (var f in archivos)
                    {
                        i++;
                        int estado; string carpeta;
                        string informe = Limpiador.Archivo(f, out estado, out carpeta);
                        t[estado]++;
                        if (carpeta != null) ultima = carpeta;
                        string progreso = "Limpiando… " + i + " de " + archivos.Count;
                        BeginInvoke(new Action(() => { Escribir(informe + "\r\n"); zona.Text = progreso; }));
                    }
                }
                catch (Exception ex)
                {
                    string m = ex.Message;
                    BeginInvoke(new Action(() => Escribir("ERROR: " + m + "\r\n")));
                }
                string resumen = Limpiador.Resumen(t);
                BeginInvoke(new Action(() =>
                {
                    Escribir(resumen + "\r\n");
                    if (ultima != null) { ultimaCarpeta = ultima; bAbrir.Enabled = true; }
                    zona.Text = "Listo: " + (t[0] + t[1]) + " foto(s) guardada(s) en \"limpias\"\r\nArrastra más fotos o carpetas aquí";
                    bFotos.Enabled = bCarpeta.Enabled = true;
                    ocupado = false;
                }));
            });
        }
    }

    static class Programa
    {
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

        [STAThread]
        static void Main(string[] args)
        {
            try { SetProcessDPIAware(); } catch (Exception) { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Ventana(args));
        }
    }
#endif
}
