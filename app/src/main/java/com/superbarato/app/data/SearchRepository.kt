package com.superbarato.app.data

import com.superbarato.app.network.CheapestResponse
import com.superbarato.app.network.HealthResponse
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
    suspend fun getHealth(): Result<HealthResponse> {
        return try {
            Result.success(RetrofitClient.apiService.getHealth())
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
