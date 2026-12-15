package com.superbarato.app.network

import retrofit2.http.GET
import retrofit2.http.Query

interface ApiService {
    @GET("api/v1/cheapest")
    suspend fun getCheapest(@Query("q") query: String): CheapestResponse

    @GET("api/v1/health")
    suspend fun getHealth(): HealthResponse
}
