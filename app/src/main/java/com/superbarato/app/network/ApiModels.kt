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

data class NearbyStore(
    val supermarket: String,
    @SerializedName("store_name") val storeName: String,
    val address: String?,
    @SerializedName("distance_km") val distanceKm: Double,
    val latitude: Double,
    val longitude: Double,
)

data class CheapestNearbyResult(
    @SerializedName("product_name") val productName: String,
    val brand: String?,
    @SerializedName("unit_size") val unitSize: String?,
    val price: Double,
    val supermarket: String,
    val url: String?,
    @SerializedName("image_url") val imageUrl: String?,
    @SerializedName("last_updated") val lastUpdated: String,
    val store: NearbyStore,
)

data class CheapestNearbyResponse(
    val query: String,
    @SerializedName("radius_km") val radiusKm: Double,
    val cheapest: CheapestNearbyResult?,
    @SerializedName("matches_found") val matchesFound: Int,
    @SerializedName("chains_in_radius") val chainsInRadius: List<String>,
    val message: String?,
)


data class LiveCheapestProduct(
    @SerializedName("supermarket_code") val supermarketCode: String,
    val supermarket: String,
    @SerializedName("external_id") val externalId: String,
    val name: String,
    val brand: String?,
    @SerializedName("unit_size") val unitSize: String?,
    val price: Double,
    @SerializedName("price_per_unit") val pricePerUnit: Double,
    @SerializedName("price_per_unit_unit") val pricePerUnitUnit: String,
    val url: String?,
    @SerializedName("image_url") val imageUrl: String?,
    @SerializedName("store_address") val storeAddress: String?,
    val source: String?,
    @SerializedName("attribution_url") val attributionUrl: String?,
    @SerializedName("valid_from") val validFrom: String?,
    @SerializedName("valid_until") val validUntil: String?,
    val conditions: String?,
    @SerializedName("promotion_type") val promotionType: String?,
    @SerializedName("promotion_min_quantity") val promotionMinQuantity: Int = 1,
    @SerializedName("flyer_edition") val flyerEdition: String?,
    @SerializedName("requires_loyalty_card") val requiresLoyaltyCard: Boolean = false,
    @SerializedName("store_flyer_association_verified") val storeFlyerAssociationVerified: Boolean = false,
    @SerializedName("store_specific_stock_verified") val storeSpecificStockVerified: Boolean = false,
    @SerializedName("availability_note") val availabilityNote: String?,
)

data class LiveCheapestError(
    @SerializedName("supermarket_code") val supermarketCode: String,
    val supermarket: String,
    val error: String,
)

data class LiveCheapestResponse(
    val query: String,
    @SerializedName("postal_code") val postalCode: String?,
    val cheapest: LiveCheapestProduct?,
    @SerializedName("matches_found") val matchesFound: Int,
    @SerializedName("supermarkets_checked") val supermarketsChecked: Int,
    @SerializedName("comparison_basis") val comparisonBasis: String?,
    val errors: List<LiveCheapestError> = emptyList(),
    val note: String,
)
