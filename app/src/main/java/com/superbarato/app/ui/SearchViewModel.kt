package com.superbarato.app.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.superbarato.app.data.SearchRepository
import com.superbarato.app.network.CheapestResult
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface SearchUiState {
    data object Idle : SearchUiState
    data object Loading : SearchUiState
    data class Found(val result: CheapestResult, val matchesFound: Int) : SearchUiState
    data class NotFound(val message: String) : SearchUiState
    data class Error(val message: String) : SearchUiState
}

class SearchViewModel(
    private val repository: SearchRepository = SearchRepository(),
) : ViewModel() {

    private val _uiState = MutableStateFlow<SearchUiState>(SearchUiState.Idle)
    val uiState: StateFlow<SearchUiState> = _uiState

    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query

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

    fun search() {
        val currentQuery = _query.value
        if (currentQuery.isBlank()) return

        _uiState.update { SearchUiState.Loading }
        viewModelScope.launch {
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
