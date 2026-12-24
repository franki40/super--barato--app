package com.superbarato.app.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.superbarato.app.location.LocationHelper
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SearchScreen(viewModel: SearchViewModel = viewModel()) {
    val query by viewModel.query.collectAsState()
    val uiState by viewModel.uiState.collectAsState()
    val staleSupermarkets by viewModel.staleSupermarkets.collectAsState()
    val nearbyRadiusKm by viewModel.nearbyRadiusKm.collectAsState()

    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()

    fun hasLocationPermission(): Boolean =
        ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) ==
                PackageManager.PERMISSION_GRANTED

    var locationDenied by remember { mutableStateOf(false) }
    var postalCode by remember { mutableStateOf("") }

    /** Pide ubicación y lanza la búsqueda; si falla el permiso, avisa y desactiva el modo cercanía. */
    fun searchNearby() {
        coroutineScope.launch {
            val location = LocationHelper.getCurrentLocation(context)
            if (location == null) {
                locationDenied = true
                viewModel.search(null)
            } else {
                locationDenied = false
                viewModel.searchLiveNearby(
                    location.latitude to location.longitude,
                    nearbyRadiusKm ?: 5.0,
                )
            }
        }
    }

    val locationPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            searchNearby()
        } else {
            locationDenied = true
            viewModel.setNearbyEnabled(false)
        }
    }

    fun onSearchClick() {
        if (nearbyRadiusKm != null) {
            if (hasLocationPermission()) {
                searchNearby()
            } else {
                locationPermissionLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
            }
        } else {
            viewModel.searchLive(postalCode)
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(title = { Text("SuperBarato") })
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(16.dp)
        ) {
            Text(
                text = "Busca un producto y te decimos solo el más barato y dónde.",
                style = MaterialTheme.typography.bodyMedium,
            )

            if (staleSupermarkets.isNotEmpty()) {
                Spacer(modifier = Modifier.height(12.dp))
                StaleDataBanner(staleSupermarkets)
            }

            Spacer(modifier = Modifier.height(16.dp))

            Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                OutlinedTextField(
                    value = query,
                    onValueChange = viewModel::onQueryChange,
                    label = { Text("Ej: leche entera, huevos, aceite...") },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                )
                Spacer(modifier = Modifier.height(8.dp))
            }

            
            Spacer(modifier = Modifier.height(8.dp))
            OutlinedTextField(
                value = postalCode,
                onValueChange = { value -> postalCode = value.filter(Char::isDigit).take(5) },
                label = { Text("Código postal (opcional)") },
                placeholder = { Text("Ej: 46002") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            )

            Spacer(modifier = Modifier.height(16.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = androidx.compose.ui.Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = "Buscar solo cerca de mí",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Switch(
                    checked = nearbyRadiusKm != null,
                    onCheckedChange = { enabled ->
                        viewModel.setNearbyEnabled(enabled)
                        if (enabled && !hasLocationPermission()) {
                            locationPermissionLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
                        }
                    },
                )
            }

            nearbyRadiusKm?.let { radiusKm ->
                Text(
                    text = "Radio máximo: %.0f km".format(radiusKm),
                    style = MaterialTheme.typography.bodySmall,
                )
                Slider(
                    value = radiusKm.toFloat(),
                    onValueChange = { viewModel.setNearbyRadiusKm(it.toDouble()) },
                    valueRange = 1f..30f,
                    steps = 28,
                )
                if (locationDenied) {
                    Text(
                        text = "No se ha podido obtener tu ubicación. Revisa el permiso de " +
                            "ubicación y que el GPS/ubicación esté activado en el móvil.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }

            Spacer(modifier = Modifier.height(12.dp))
            Button(
                onClick = { onSearchClick() },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(if (nearbyRadiusKm != null) "Buscar el más barato cerca de mí" else "Buscar el más barato")
            }

            Spacer(modifier = Modifier.height(24.dp))

            when (val state = uiState) {
                is SearchUiState.Idle -> {
                    // Sin resultado aún: no mostramos nada
                }
                is SearchUiState.Loading -> {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.Center,
                    ) {
                        CircularProgressIndicator()
                    }
                }
                is SearchUiState.Found -> ResultCard(state)
                is SearchUiState.LiveFound -> LiveResultCard(state)
                is SearchUiState.NotFound -> Text(
                    text = state.message,
                    style = MaterialTheme.typography.bodyLarge,
                )
                is SearchUiState.Error -> Text(
                    text = "Error: ${state.message}",
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyLarge,
                )
            }
        }
    }
}

@Composable
private fun StaleDataBanner(supermarkets: List<String>) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.errorContainer,
        ),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = "⚠️ Datos posiblemente desactualizados",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onErrorContainer,
                fontWeight = FontWeight.Bold,
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = "La comprobación diaria no ha podido leer los precios de: " +
                    supermarkets.joinToString(", ") +
                    ". Es posible que esas webs hayan cambiado su página.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onErrorContainer,
            )
        }
    }
}

@Composable
private fun ResultCard(state: SearchUiState.Found) {
    val result = state.result
    Card(
        modifier = Modifier.fillMaxWidth(),
        elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
    ) {
        Column(modifier = Modifier.padding(20.dp)) {
            Text(
                text = result.supermarket,
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Bold,
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = result.productName,
                style = MaterialTheme.typography.titleMedium,
            )
            if (!result.unitSize.isNullOrBlank()) {
                Text(
                    text = result.unitSize,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            Spacer(modifier = Modifier.height(12.dp))
            Text(
                text = "%.2f €".format(result.price),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Comparado entre ${state.matchesFound} opciones equivalentes",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            state.store?.let { store ->
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = "📍 %s a %.1f km".format(store.storeName, store.distanceKm),
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.Bold,
                )
                if (!store.address.isNullOrBlank()) {
                    Text(
                        text = store.address,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}


@Composable
private fun LiveResultCard(state: SearchUiState.LiveFound) {
    val result = state.result
    val uriHandler = LocalUriHandler.current
    Card(
        modifier = Modifier.fillMaxWidth(),
        elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
    ) {
        Column(modifier = Modifier.padding(20.dp)) {
            Text(
                text = result.supermarket,
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Bold,
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(text = result.name, style = MaterialTheme.typography.titleMedium)
            if (!result.unitSize.isNullOrBlank()) {
                Text(text = result.unitSize, style = MaterialTheme.typography.bodySmall)
            }
            Spacer(modifier = Modifier.height(12.dp))
            Text(
                text = "%.2f €".format(result.price),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
            )
            Text(
                text = "%.2f €/%s".format(result.pricePerUnit, result.pricePerUnitUnit),
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.SemiBold,
            )
            if (!result.conditions.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = "Oferta: ${result.conditions}" +
                        if (result.promotionMinQuantity > 1) {
                            " (mínimo ${result.promotionMinQuantity} unidades)"
                        } else "",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            if (result.requiresLoyaltyCard) {
                Text(
                    text = "Requiere tarjeta de fidelización.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }
            if (!result.validUntil.isNullOrBlank()) {
                Text(
                    text = "Válida hasta ${result.validUntil}",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            if (!result.storeAddress.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(text = result.storeAddress, style = MaterialTheme.typography.bodySmall)
            }
            if (!result.availabilityNote.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = result.availabilityNote,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            result.attributionUrl?.let { sourceUrl ->
                TextButton(onClick = { uriHandler.openUri(sourceUrl) }) {
                    Text("Fuente: Qué Comprar")
                }
            }
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Comparado entre ${state.matchesFound} opciones equivalentes",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
