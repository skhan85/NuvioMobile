package com.nuvio.app.khanflix

import com.nuvio.app.features.addons.AddonRepository
import com.nuvio.app.core.network.createApiHttpClient
import io.ktor.http.Url

/**
 * Runtime bridge connecting the KhanFliX KMP modules (handoff, data saver, offline manager,
 * and playback mode state) into NuvioMobile's shared Compose screens.
 */
object KhanFlixFeatureBridge {
    private val handoffClient by lazy { KhanFlixHandoffClient(createApiHttpClient()) }

    val offlineManager: KhanFlixOfflineManager by lazy { KhanFlixOfflineManager() }
    var dataSaverConfig: DataSaverConfig = DataSaverConfig()
    var playbackModeState: PlaybackModeState = PlaybackModeState()
    var isCellularConnection: Boolean = false

    fun kuiperProfileHeaders(): Map<String, String> =
        mapOf("X-Kuiper-Profile" to KhanFlixDataSaver.kuiperProfileHeader(isCellularConnection))

    fun resolveKuiperBaseUrl(preferredAddonId: String? = null): String? {
        val addons = AddonRepository.uiState.value.addons
        // Fork: an addon's name and id live on its manifest, which is null until it has loaded.
        val candidate = addons.firstOrNull {
            it.manifest?.name?.contains("kuiper", ignoreCase = true) == true ||
                it.manifestUrl.contains("kuiper", ignoreCase = true)
        } ?: preferredAddonId?.let { id -> addons.firstOrNull { it.manifest?.id == id } }
            ?: return null
        return runCatching {
            val parsed = Url(candidate.manifestUrl)
            if (parsed.host.isBlank()) return@runCatching null
            val port = parsed.specifiedPort
            val defaultPort = parsed.protocol.defaultPort
            buildString {
                append(parsed.protocol.name)
                append("://")
                append(parsed.host)
                if (port > 0 && port != defaultPort) {
                    append(':')
                    append(port)
                }
            }
        }.getOrNull()
    }

    suspend fun sendToAppleTv(
        preferredAddonId: String?,
        tmdbId: String,
        type: String,
        season: Int?,
        episode: Int?,
        streamUrl: String?,
        subtitleUrl: String?,
        positionMs: Long,
    ): Boolean {
        val baseUrl = resolveKuiperBaseUrl(preferredAddonId) ?: return false
        return handoffClient.sendToTv(
            kuiperBaseUrl = baseUrl,
            payload = HandoffPayload(
                tmdbId = tmdbId,
                type = type,
                season = season,
                episode = episode,
                streamUrl = streamUrl,
                subtitleUrl = subtitleUrl,
                positionMs = positionMs,
            ),
        )
    }

    suspend fun popPendingHandoff(
        preferredAddonId: String? = null,
        device: String = "mobile",
    ): HandoffPayload? {
        val baseUrl = resolveKuiperBaseUrl(preferredAddonId) ?: return null
        return handoffClient.popHandoff(baseUrl, device = device)
    }

    suspend fun nextEpisodeHint(
        preferredAddonId: String? = null,
        imdbId: String,
        viewerKey: String = "default",
    ): NextEpisodeHint? {
        val baseUrl = resolveKuiperBaseUrl(preferredAddonId) ?: return null
        return handoffClient.fetchNextEpisodeHint(baseUrl, imdbId = imdbId, viewerKey = viewerKey)
    }
}
