# Feed de Práctica

Es una red social de mentira para practicar scripts en el laboratorio. Tiene 6 cuentas (`demo_ana` … `demo_fede`), cada una con 8 reels y 6 publicaciones. No pide permisos ni usa internet: todo queda guardado en el teléfono.

Incluye a propósito lo que un script tiene que aprender a manejar:
- **Búsqueda** de cuentas y **pestañas** (Reels y Publicaciones).
- **Elementos fijados** (📌) que aparecen arriba aunque sean viejos.
- **Me gusta y Repost se deshacen** si se tocan de nuevo. El estado se lee en la propiedad `selected` del botón.
- Publicaciones **sin repost** y publicaciones **de video**.
- Al empezar, las publicaciones viejas **ya tienen** me gusta y repost, para practicar la parada temprana.
- La casilla «Simular "Acción bloqueada"» en la pantalla de inicio, para practicar el manejo de errores.
- El botón «Reiniciar datos», que vuelve al estado inicial antes de cada clase.

Paquete: `co.logincontrol.practica`

## Compilar la APK

**Con Android Studio:** abre esta carpeta (`apps/feed_practica`) y usa *Build → Build APK(s)*.

La APK ya compilada está en esta carpeta: `FeedPractica.apk`.

**Sin Android Studio:** necesitas el JDK y el Android SDK con `build-tools;35.0.1` (o más nuevo) y `platforms;android-34`. Con build-tools 34 no compila: su `d8` falla con el JDK 21. Luego ejecuta:

```
python compilar_apk.py --sdk "C:\ruta\al\Android\Sdk"
```

Deja `FeedPractica.apk` en esta carpeta, firmada con una clave de depuración. Para instalarla, usa la pestaña Archivos de Login Control → «Instalar APK en los seleccionados…».
