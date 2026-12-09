---
name: internet-usb-granja
description: Pasa el internet de los teléfonos de la granja de WiFi a USB (a través de este PC, con gnirehtet) o lo devuelve a WiFi. Úsala cuando pidan "internet por USB", "conectar los teléfonos por la granja y no por WiFi", "arrancar gnirehtet", "los teléfonos no tienen internet", "volver a WiFi" o "encender el WiFi de los teléfonos".
---

# Internet por USB para la granja

Los teléfonos se controlan por USB (adb) y reciben internet por ese mismo cable con
**gnirehtet** (internet inverso de Genymobile). El PC hace de puente: todos los teléfonos
salen a internet con la IP pública de este PC.

**Forma preferida: la ventana de Login Control 3.0.** Tiene el botón "🌐 Internet por USB"
(arriba) y la sección Red → Internet por USB, que hacen todos los pasos de abajo, comprueban
cada teléfono y vuelven a levantar los túneles caídos. Usa `gnirehtet.exe`/`gnirehtet.apk` de
`tools\gnirehtet\gnirehtet-rust-win64` y adb de `tools\scrcpy`, dentro de la carpeta del
programa. Si la ventana está abierta con el internet USB activo, **no** arranques otro relay
a mano: el de la ventana ya atiende a los teléfonos. **Al cerrar la ventana se cierran todos los
túneles y todos los `gnirehtet.exe` del PC** (también el de `C:\Users\DATA\gnirehtet`) y se enciende
el Wi-Fi de esos teléfonos. Si después hace falta internet por USB sin la ventana, usa el método
manual de abajo. Lo de abajo es el método manual, sin la ventana.

Todo está instalado en `C:\Users\DATA\gnirehtet`:

| Archivo | Qué hace |
|---|---|
| `gnirehtet.exe` | Relay del PC (tiene que quedarse abierto) |
| `gnirehtet.apk` | App que va en cada teléfono (ya instalada en los 18 S20) |
| `iniciar_internet_usb.bat` | Comando 1: internet por USB |
| `volver_a_wifi.bat` | Comando 2: volver a WiFi |

adb: `C:\Users\DATA\AppData\Local\Microsoft\WinGet\Packages\Genymobile.scrcpy_Microsoft.Winget.Source_8wekyb3d8bbwe\scrcpy-win64-v4.1\adb.exe` (está en el PATH).

**Hay dos servidores adb.** El normal escucha en el 5037 y el de Panda en el 5038. Los teléfonos
se reparten entre los dos, y cada uno lo tiene un solo servidor. Haz cada paso de abajo una vez por servidor:
```powershell
foreach ($port in 5037, 5038) {
  $env:ANDROID_ADB_SERVER_PORT = "$port"
  $s = adb devices | Select-String "\tdevice$" | ForEach-Object { ($_ -split "\t")[0] }
  # ... comandos por teléfono con $s ...
}
$env:ANDROID_ADB_SERVER_PORT = $null
```
`gnirehtet.exe start <SERIE>` también respeta `ANDROID_ADB_SERVER_PORT`. `autorun` solo ve los
teléfonos del 5037, así que a los del 5038 hay que darles `start` uno por uno.

**Quitar un permiso a gnirehtet** (por ejemplo bloquear sus notificaciones con `pm revoke`) cierra
la app y corta el túnel. Después de cambiar permisos en los teléfonos, vuelve a hacer el paso 5 en todos.

## Comando 1 — Internet por USB

1. Mira si el relay ya está abierto: `Get-Process gnirehtet -ErrorAction SilentlyContinue`.
   Si ya hay uno, no abras otro (usan el mismo puerto 31416).
2. Si no está abierto, arráncalo en una ventana visible (no lo lances oculto: el usuario tiene que poder verlo y cerrarlo):
   ```powershell
   $env:ADB = (Get-Command adb).Source
   Start-Process C:\Users\DATA\gnirehtet\gnirehtet.exe -ArgumentList "autorun" -WorkingDirectory C:\Users\DATA\gnirehtet
   ```
   (El usuario puede hacer lo mismo con doble clic en `iniciar_internet_usb.bat`.)
   `autorun` activa gnirehtet en cada teléfono conectado y en los que se conecten después.
3. Apaga el WiFi en todos los teléfonos:
   ```powershell
   $s = adb devices | Select-String "\tdevice$" | ForEach-Object { ($_ -split "\t")[0] }
   foreach ($d in $s) { adb -s $d shell svc wifi disable }
   ```
4. Comprueba cada teléfono (el ping no sirve: gnirehtet no pasa ICMP; usa HTTP):
   ```powershell
   foreach ($d in $s) { "$d " + ((adb -s $d shell "settings get global wifi_on; (printf 'GET / HTTP/1.0\r\nHost: example.com\r\n\r\n'; sleep 4) | toybox nc example.com 80 | head -1") -join " | ") }
   ```
   Cada uno debe dar `0 | HTTP/1.1 200 OK`.
5. Si alguno falla (`No route to host` o vacío), reactiva su túnel y vuelve a probar a los pocos segundos:
   ```powershell
   $env:ADB = (Get-Command adb).Source
   & C:\Users\DATA\gnirehtet\gnirehtet.exe start <SERIE>
   ```

### Teléfono nuevo (sin la app instalada)

```powershell
adb -s <SERIE> install -r C:\Users\DATA\gnirehtet\gnirehtet.apk
adb -s <SERIE> shell appops set com.genymobile.gnirehtet ACTIVATE_VPN allow
```
Google Play Protect bloquea la instalación ("Unsafe app blocked") porque la app es para un
Android antiguo. **Pide permiso al usuario antes** de pulsar *More details → Install anyway*
en el aviso. El enlace "Install anyway" está en la última línea del párrafo de texto, no es un
botón aparte. El `appops` evita el aviso de VPN en el teléfono.

## Comando 2 — Volver a WiFi

Enciende el WiFi y para gnirehtet en cada teléfono:
```powershell
$s = adb devices | Select-String "\tdevice$" | ForEach-Object { ($_ -split "\t")[0] }
foreach ($d in $s) {
  adb -s $d shell svc wifi enable
  adb -s $d shell am start -a com.genymobile.gnirehtet.STOP -n com.genymobile.gnirehtet/.GnirehtetActivity
}
```
(El usuario puede hacer lo mismo con doble clic en `volver_a_wifi.bat`.) Después dile que
puede cerrar la ventana de gnirehtet. No la cierres tú sin preguntar, y nunca pares
procesos `cmd` en general.

## Avisos para el usuario

- Si se cierra la ventana de gnirehtet o se reinicia el PC, los teléfonos con el WiFi
  apagado se quedan sin internet hasta que se vuelva a ejecutar el Comando 1.
- Con internet por USB, "Activar ADB por Wi-Fi" de Login Control no funciona (los
  teléfonos no tienen WiFi).
