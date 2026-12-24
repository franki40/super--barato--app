package com.superbarato.app.data

import com.superbarato.app.network.CheapestNearbyResponse
import com.superbarato.app.network.CheapestResponse
import com.superbarato.app.network.HealthResponse
import com.superbarato.app.network.LiveCheapestResponse
import com.superbarato.app.network.RetrofitClient

/**
 * Capa de datos: aísla al resto de la app de los detalles de Retrofit,
 * para que mañana se pueda cambiar la fuente (otra URL, caché local, etc.)
 * sin tocar la UI.
 */
class SearchRepository {

    suspend fun findCheapest(query: String): Result<CheapestResponse> {
        return try {
            val response = RetrofitClient.apiService.getCheapest(query.trim())
            Result.success(response)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    /**
     * Estado de los scrapers del backend (que se ejecutan una vez al día).
     * Se usa para avisar al usuario si la web de algún supermercado parece
     * haber cambiado y sus precios pueden no estar actualizados.
     */

    /**
     * Búsqueda en vivo: devuelve un único ganador con vigencia y condiciones
     * de promoción. El CP permite seleccionar sucursales concretas cuando
     * la fuente dispone de esa correspondencia.
     */
    suspend fun findCheapestLive(
        query: String,
        postalCode: String?,
        latitude: Double? = null,
        longitude: Double? = null,
        radiusKm: Double? = null,
    ): Result<LiveCheapestResponse> {
        return try {
            Result.success(
                RetrofitClient.apiService.getLiveCheapest(
                    query.trim(), postalCode, latitude, longitude, radiusKm
                )
            )
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun getHealth(): Result<HealthResponse> {
        return try {
            Result.success(RetrofitClient.apiService.getHealth())
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    /**
     * Igual que findCheapest, pero restringido a supermercados con una
     * tienda física dentro de radiusKm alrededor de (lat, lon).
     */
    suspend fun findCheapestNearby(
        query: String,
        lat: Double,
        lon: Double,
        radiusKm: Double,
    ): Result<CheapestNearbyResponse> {
        return try {
            val response = RetrofitClient.apiService.getCheapestNearby(
                query.trim(), lat, lon, radiusKm
            )
            Result.success(response)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
