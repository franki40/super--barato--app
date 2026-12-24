package com.superbarato.app.network

import retrofit2.http.GET
import retrofit2.http.Query

interface ApiService {
    @GET("api/v1/cheapest")
    suspend fun getCheapest(@Query("q") query: String): CheapestResponse

    @GET("api/v1/cheapest-nearby")
    suspend fun getCheapestNearby(
        @Query("q") query: String,
        @Query("lat") lat: Double,
        @Query("lon") lon: Double,
        @Query("radius_km") radiusKm: Double,
    ): CheapestNearbyResponse

    @GET("api/v1/live-cheapest")
    suspend fun getLiveCheapest(
        @Query("q") query: String,
        @Query("postal_code") postalCode: String? = null,
        @Query("latitude") latitude: Double? = null,
        @Query("longitude") longitude: Double? = null,
        @Query("radius_km") radiusKm: Double? = null,
    ): LiveCheapestResponse

    @GET("api/v1/health")
    suspend fun getHealth(): HealthResponse
}
