package com.superbarato.app.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.superbarato.app.data.SearchRepository
import com.superbarato.app.network.CheapestResult
import com.superbarato.app.network.NearbyStore
import com.superbarato.app.network.LiveCheapestProduct
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface SearchUiState {
    data object Idle : SearchUiState
    data object Loading : SearchUiState
    data class Found(
        val result: CheapestResult,
        val matchesFound: Int,
        // Solo se rellena cuando la búsqueda fue "por cercanía": qué tienda
        // física concreta es, y a qué distancia está del usuario.
        val store: NearbyStore? = null,
    ) : SearchUiState
    data class LiveFound(
        val result: LiveCheapestProduct,
        val matchesFound: Int,
        val comparisonBasis: String?,
    ) : SearchUiState
    data class NotFound(val message: String) : SearchUiState
    data class Error(val message: String) : SearchUiState
}

/** Radio por defecto (km) al activar la búsqueda por cercanía. */
const val DEFAULT_NEARBY_RADIUS_KM = 5.0

class SearchViewModel(
    private val repository: SearchRepository = SearchRepository(),
) : ViewModel() {

    private val _uiState = MutableStateFlow<SearchUiState>(SearchUiState.Idle)
    val uiState: StateFlow<SearchUiState> = _uiState

    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query

    // Radio máximo (km) para la búsqueda "por cercanía". Si es null, el modo
    // de cercanía está desactivado y se busca en todos los supermercados.
    private val _nearbyRadiusKm = MutableStateFlow<Double?>(null)
    val nearbyRadiusKm: StateFlow<Double?> = _nearbyRadiusKm

    fun setNearbyEnabled(enabled: Boolean) {
        _nearbyRadiusKm.update { if (enabled) (it ?: DEFAULT_NEARBY_RADIUS_KM) else null }
    }

    fun setNearbyRadiusKm(radiusKm: Double) {
        _nearbyRadiusKm.update { radiusKm }
    }

    // Nombres de los supermercados cuya web parece haber cambiado (el backend
    // la comprueba una vez al día): si no está vacío, se avisa en pantalla.
    private val _staleSupermarkets = MutableStateFlow<List<String>>(emptyList())
    val staleSupermarkets: StateFlow<List<String>> = _staleSupermarkets

    init {
        checkDataFreshness()
    }

    fun onQueryChange(newValue: String) {
        _query.update { newValue }
    }

    /** Consulta /api/v1/health para saber si algún scraper lleva días sin poder leer su web. */
    fun checkDataFreshness() {
        viewModelScope.launch {
            repository.getHealth().onSuccess { health ->
                val stale = health.supermarketStatus
                    .filter { it.likelySiteChanged }
                    .map { it.name }
                _staleSupermarkets.update { stale }
            }
            // Si falla la consulta de salud, no molestamos al usuario con un
            // segundo error: la búsqueda normal ya informará si el backend
            // no responde.
        }
    }


    /** Busca en fuentes en vivo y, si se facilita, limita por código postal. */
    fun searchLive(postalCodeInput: String) {
        val currentQuery = _query.value
        if (currentQuery.isBlank()) return
        val postalCode = postalCodeInput.trim().takeIf { it.isNotEmpty() }
        if (postalCode != null && !postalCode.matches(Regex("\\d{5}"))) {
            _uiState.update { SearchUiState.Error("El código postal debe tener cinco cifras.") }
            return
        }

        _uiState.update { SearchUiState.Loading }
        viewModelScope.launch {
            repository.findCheapestLive(currentQuery, postalCode)
                .onSuccess { response ->
                    val cheapest = response.cheapest
                    _uiState.update {
                        if (cheapest != null) {
                            SearchUiState.LiveFound(
                                result = cheapest,
                                matchesFound = response.matchesFound,
                                comparisonBasis = response.comparisonBasis,
                            )
                        } else {
                            SearchUiState.NotFound(
                                response.errors.firstOrNull()?.error
                                    ?: "No se ha encontrado ese producto en las fuentes disponibles."
                            )
                        }
                    }
                }
                .onFailure { throwable ->
                    _uiState.update {
                        SearchUiState.Error(
                            throwable.message ?: "No se ha podido conectar con el buscador en vivo."
                        )
                    }
                }
        }
    }

    /** Búsqueda en vivo por GPS; el backend limita las cadenas a tiendas dentro del radio. */
    fun searchLiveNearby(location: Pair<Double, Double>?, radiusKm: Double) {
        val currentQuery = _query.value
        if (currentQuery.isBlank()) return
        if (location == null) {
            _uiState.update { SearchUiState.Error("No se ha podido obtener tu ubicación.") }
            return
        }
        _uiState.update { SearchUiState.Loading }
        viewModelScope.launch {
            repository.findCheapestLive(
                currentQuery, null, location.first, location.second, radiusKm
            ).onSuccess { response ->
                val cheapest = response.cheapest
                _uiState.update {
                    if (cheapest != null) SearchUiState.LiveFound(
                        result = cheapest,
                        matchesFound = response.matchesFound,
                        comparisonBasis = response.comparisonBasis,
                    ) else SearchUiState.NotFound(
                        response.errors.firstOrNull()?.error
                            ?: "No se ha encontrado ese producto en las tiendas localizadas dentro del radio."
                    )
                }
            }.onFailure { throwable ->
                _uiState.update {
                    SearchUiState.Error(
                        throwable.message ?: "No se ha podido conectar con el buscador en vivo."
                    )
                }
            }
        }
    }

    /**
     * Lanza la búsqueda. Si el modo "por cercanía" está activo, `location`
     * debe traer la posición actual del usuario (la UI la pide antes de
     * llamar a esto, tras comprobar el permiso de ubicación); si no se tiene
     * ubicación todavía, se informa como error en vez de buscar sin filtrar.
     */
    fun search(location: Pair<Double, Double>? = null) {
        val currentQuery = _query.value
        if (currentQuery.isBlank()) return

        val radiusKm = _nearbyRadiusKm.value
        if (radiusKm != null && location == null) {
            _uiState.update {
                SearchUiState.Error(
                    "Activa la ubicación para buscar por cercanía."
                )
            }
            return
        }

        _uiState.update { SearchUiState.Loading }
        viewModelScope.launch {
            if (radiusKm != null && location != null) {
                repository.findCheapestNearby(currentQuery, location.first, location.second, radiusKm)
                    .onSuccess { response ->
                        val cheapest = response.cheapest
                        _uiState.update {
                            if (cheapest != null) {
                                SearchUiState.Found(
                                    result = CheapestResult(
                                        productName = cheapest.productName,
                                        brand = cheapest.brand,
                                        unitSize = cheapest.unitSize,
                                        price = cheapest.price,
                                        supermarket = cheapest.supermarket,
                                        url = cheapest.url,
                                        imageUrl = cheapest.imageUrl,
                                        lastUpdated = cheapest.lastUpdated,
                                    ),
                                    matchesFound = response.matchesFound,
                                    store = cheapest.store,
                                )
                            } else {
                                SearchUiState.NotFound(
                                    response.message
                                        ?: "No se ha encontrado ese producto cerca de ti todavía."
                                )
                            }
                        }
                    }
                    .onFailure { throwable ->
                        _uiState.update {
                            SearchUiState.Error(
                                throwable.message ?: "No se ha podido conectar con el servidor."
                            )
                        }
                    }
                return@launch
            }

            repository.findCheapest(currentQuery)
                .onSuccess { response ->
                    val cheapest = response.cheapest
                    _uiState.update {
                        if (cheapest != null) {
                            SearchUiState.Found(cheapest, response.matchesFound)
                        } else {
                            SearchUiState.NotFound(
                                response.message
                                    ?: "No se ha encontrado ese producto todavía."
                            )
                        }
                    }
                }
                .onFailure { throwable ->
                    _uiState.update {
                        SearchUiState.Error(
                            throwable.message ?: "No se ha podido conectar con el servidor."
                        )
                    }
                }
        }
    }
}
