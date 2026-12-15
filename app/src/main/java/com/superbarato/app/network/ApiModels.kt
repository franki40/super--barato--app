package com.superbarato.app.network

import com.google.gson.annotations.SerializedName

data class CheapestResult(
    @SerializedName("product_name") val productName: String,
    val brand: String?,
    @SerializedName("unit_size") val unitSize: String?,
    val price: Double,
    val supermarket: String,
    val url: String?,
    @SerializedName("image_url") val imageUrl: String?,
    @SerializedName("last_updated") val lastUpdated: String,
)

data class CheapestResponse(
    val query: String,
    val cheapest: CheapestResult?,
    @SerializedName("matches_found") val matchesFound: Int,
    val message: String?,
)

data class SupermarketStatus(
    val code: String,
    val name: String,
    @SerializedName("last_run_at") val lastRunAt: String?,
    @SerializedName("last_success_at") val lastSuccessAt: String?,
    @SerializedName("last_products_found") val lastProductsFound: Int,
    @SerializedName("consecutive_failures") val consecutiveFailures: Int,
    @SerializedName("likely_site_changed") val likelySiteChanged: Boolean,
    @SerializedName("last_error") val lastError: String?,
)

data class HealthResponse(
    val status: String,
    @SerializedName("last_scrape_run") val lastScrapeRun: String?,
    @SerializedName("supermarkets_loaded") val supermarketsLoaded: List<String>,
    @SerializedName("supermarket_status") val supermarketStatus: List<SupermarketStatus>,
)
