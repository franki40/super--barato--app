package com.superbarato.app.location

import android.content.Context
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import android.os.Looper
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

/**
 * Obtiene una posición GPS/red actual sin depender de Google Play Services
 * (usa directamente android.location, disponible en cualquier dispositivo).
 * Asume que el permiso de ubicación YA fue concedido; la pantalla debe
 * comprobarlo antes de llamar a esto.
 */
object LocationHelper {

    suspend fun getCurrentLocation(context: Context): Location? {
        val manager = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager
            ?: return null

        val providers = listOfNotNull(
            LocationManager.GPS_PROVIDER.takeIf { manager.isProviderEnabled(it) },
            LocationManager.NETWORK_PROVIDER.takeIf { manager.isProviderEnabled(it) },
        )
        if (providers.isEmpty()) return null

        // Si ya hay una posición reciente conocida, se usa directamente (más
        // rápido que esperar un nuevo fix, especialmente en interiores).
        val lastKnown = providers.mapNotNull { runCatching { manager.getLastKnownLocation(it) }.getOrNull() }
            .maxByOrNull { it.time }
        if (lastKnown != null && System.currentTimeMillis() - lastKnown.time < 5 * 60_000) {
            return lastKnown
        }

        return suspendCancellableCoroutine { continuation ->
            var resumed = false
            val listener = object : LocationListener {
                override fun onLocationChanged(location: Location) {
                    if (!resumed) {
                        resumed = true
                        runCatching { manager.removeUpdates(this) }
                        continuation.resume(location)
                    }
                }

                @Deprecated("Deprecated en Android API, pero aún parte de la interfaz")
                override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) {}
            }

            try {
                manager.requestLocationUpdates(
                    providers.first(), 0L, 0f, listener, Looper.getMainLooper()
                )
            } catch (e: SecurityException) {
                continuation.resume(lastKnown)
                return@suspendCancellableCoroutine
            }

            continuation.invokeOnCancellation {
                runCatching { manager.removeUpdates(listener) }
            }

            // Si no llega ningún fix nuevo en 10s, nos conformamos con el
            // último conocido (puede ser null si nunca hubo ninguno).
            android.os.Handler(Looper.getMainLooper()).postDelayed({
                if (!resumed) {
                    resumed = true
                    runCatching { manager.removeUpdates(listener) }
                    if (continuation.isActive) continuation.resume(lastKnown)
                }
            }, 10_000L)
        }
    }
}
