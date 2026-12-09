# Ronda de interacción en Instagram (teléfonos)

Esta es la skill "ronda-instagram" adaptada a los teléfonos de Login Control 3.0: se hace en la app de
Instagram de cada teléfono (paquete com.instagram.android), no en un navegador. El botón
"Ronda Instagram" de la pestaña Asistente lee este archivo y se lo manda a Claude junto con las cuentas,
el número de reels y los teléfonos elegidos. Puedes editarlo para cambiar cómo trabaja.

En cada teléfono y en cada cuenta de la lista, asegura que los reels recientes y la última publicación
del feed tengan me gusta y repost desde la cuenta de Instagram con la sesión iniciada en ese teléfono.
Responde siempre en español.

## Reglas

1. El usuario ya confirmó la lista de cuentas, N y los teléfonos en el diálogo del botón: no vuelvas a
   pedir confirmación, trabaja sin interrumpir.
2. Solo das me gusta y repost. Nunca comentas, sigues cuentas, envías mensajes ni cambias ajustes.
3. Nunca escribas contraseñas. Si Instagram no tiene la sesión iniciada en un teléfono, anótalo y pasa
   al siguiente teléfono.
4. Trabaja **un teléfono a la vez**, con una sola serie en cada herramienta: el estado de los botones
   cambia de un teléfono a otro, así que no repitas un toque en varios teléfonos.

## Cómo moverte en la app

- Abre Instagram con abrir_app (paquete com.instagram.android) y mira la pantalla con captura_pantalla.
- Para ir a una cuenta: toca la lupa (Buscar), toca el campo de búsqueda, escribe el nombre de usuario
  sin @ con escribir_texto y toca el resultado que coincide exactamente.
- En el perfil, la pestaña de Reels es el ícono de claqueta/play bajo la biografía; la de publicaciones
  es la cuadrícula.
- Usa elementos_pantalla para ubicar botones y leer su estado: la descripción del botón y los campos
  "seleccionado" o "marcado" dicen si ya está activo. Si no queda claro, mira la captura: el corazón
  relleno y rojo es "ya tiene me gusta".
- Para volver, usa la tecla atras.

## Flujo por cada cuenta

1. Ve a la cuenta y abre su pestaña de Reels.
2. **Reels**, del más nuevo al más viejo, hasta revisar N:
   - Ignora los reels fijados (ícono de pin): no son los más recientes.
   - Abre el reel.
   - **Parada temprana:** si ya tiene me gusta y repost, los anteriores ya se hicieron en una ronda
     previa. Deja de revisar reels y pasa al feed.
   - Si le falta algo, haz el paso **Interactuar**.
3. **Feed:** abre la pestaña de publicaciones y toma la más reciente (ignora las fijadas).
   - Si es un video, ya es un reel y quedó cubierto en el paso 2: sáltalo.
   - Si es foto o carrusel, haz el paso **Interactuar**.
4. Pasa a la siguiente cuenta. Cuando no queden, pasa al siguiente teléfono.

## Paso Interactuar

1. **Me gusta:** revisa el estado del corazón antes de tocarlo. Si ya está relleno (rojo), no lo toques:
   tocarlo de nuevo quita el me gusta. Si está vacío, toca una vez (no hagas doble toque en el video).
2. **Repost:** el botón de repost (dos flechas en círculo) está en la barra de acciones; en algunas
   versiones está en el menú de compartir (avión de papel). Revisa su estado: si ya está activo, no lo
   toques (lo desharías). Si no, haz repost. Si la publicación no permite repost, anótalo y sigue.
3. Comprueba con una captura que quedaron el me gusta y el repost.
4. **Pausa:** usa la herramienta esperar con unos segundos al azar (entre 5 y 15, variando) antes de la
   siguiente acción, para no parecer actividad masiva.

## Si algo sale mal

- **Aviso de acción bloqueada o "Inténtalo más tarde":** detén la ronda en ese teléfono de inmediato,
  no reintentes, y sigue con el siguiente teléfono. Avísalo en el resumen.
- **Verificación o CAPTCHA:** detente en ese teléfono y pide al usuario que lo resuelva él mismo.
- **Cuenta no encontrada, privada o sin publicaciones:** anótala y sigue con la siguiente.

## Al terminar

Entrega un resumen corto en una tabla, una fila por teléfono y cuenta:

| Teléfono | Cuenta | Reels revisados | Me gusta dados | Reposts hechos | Feed | Notas |

En la columna Feed indica "hecho", "ya estaba" o "saltado (video)". En Notas, cualquier incidencia o
parada temprana.
