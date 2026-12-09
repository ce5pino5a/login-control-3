# Ubicación de prueba para tus apps

La sección **Ubicación de prueba (solo apps propias)** de la pestaña Control envía a los teléfonos seleccionados esta orden:

```
am broadcast -a co.logincontrol.DEBUG_SET_LOCATION -p <paquete de tu app> --es lat <latitud> --es lng <longitud>
```

No cambia el GPS del teléfono ni lo que ven otras apps. La orden va dirigida solo al paquete que escribas (`-p`), y solo la usa tu app si incluye el receptor de abajo. Sirve para probar funciones que dependen de la ubicación (precios por ciudad, zonas de entrega, búsquedas cercanas) sin moverte.

## 1. Receptor en tu app (Kotlin)

Requiere `androidx.core` 1.9 o posterior.

```kotlin
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.location.Location
import android.os.SystemClock
import androidx.core.content.ContextCompat

/** Ubicación fija para pruebas, enviada desde Login Control 3.0. Solo se activa en la versión de depuración. */
object TestLocation {
    const val ACTION = "co.logincontrol.DEBUG_SET_LOCATION"

    @Volatile
    var override: Location? = null
        private set

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.hasExtra("clear")) {
                override = null
                return
            }
            val lat = intent.getStringExtra("lat")?.toDoubleOrNull() ?: return
            val lng = intent.getStringExtra("lng")?.toDoubleOrNull() ?: return
            override = Location("logincontrol").apply {
                latitude = lat
                longitude = lng
                accuracy = 5f
                time = System.currentTimeMillis()
                elapsedRealtimeNanos = SystemClock.elapsedRealtimeNanos()
            }
        }
    }

    fun register(context: Context) {
        // EXPORTED hace falta para recibir órdenes de `adb shell` en Android 14+.
        // Por eso se registra solo en depuración: la versión publicada no acepta esta orden.
        ContextCompat.registerReceiver(
            context.applicationContext, receiver, IntentFilter(ACTION), ContextCompat.RECEIVER_EXPORTED
        )
    }
}
```

## 2. Activarlo solo en depuración

En tu clase `Application`:

```kotlin
class MiApp : Application() {
    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) TestLocation.register(this)
    }
}
```

## 3. Usarlo donde lees la ubicación

```kotlin
val ubicacion = TestLocation.override ?: fusedLocationClient.lastLocation.await()
```

Si tienes un solo punto de tu código que entrega la ubicación al resto de la app (un repositorio o un `LocationProvider` propio), pon la línea ahí y no tendrás que tocar nada más.

## 4. Probar

1. Instala la versión de depuración de tu app en los teléfonos (pestaña Archivos → Instalar APK).
2. En la pestaña Control, escribe el paquete (por ejemplo `co.miempresa.miapp`), la latitud y la longitud, y pulsa **Enviar a los seleccionados**. Bogotá, por ejemplo, es `4.7110`, `-74.0721`.
3. El registro muestra `Broadcast completed` por cada teléfono. Tu app usará esa ubicación desde ese momento.

Para volver al GPS real, en la pestaña Consola, con los teléfonos seleccionados:

```
shell am broadcast -a co.logincontrol.DEBUG_SET_LOCATION -p co.miempresa.miapp --es clear 1
```

o reinicia tu app: la ubicación de prueba solo vive en memoria.
