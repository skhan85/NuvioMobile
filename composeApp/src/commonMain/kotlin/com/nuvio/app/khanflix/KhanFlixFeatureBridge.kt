package com.nuvio.app.khanflix

import com.nuvio.app.features.addons.AddonRepository
import com.nuvio.app.features.mdblist.createMdbListHttpClient
import io.ktor.http.Url

/**
 * Runtime bridge connecting the KhanFliX KMP modules (handoff, data saver, offline manager,
 * and playback mode state) into NuvioMobile's shared Compose screens.
 */
object KhanFlixFeatureBridge {
    private val handoffClient by lazy { KhanFlixHandoffClient(createMdbListHttpClient()) }

    val offlineManager: KhanFlixOfflineManager by lazy { KhanFlixOfflineManager() }
    var dataSaverConfig: DataSaverConfig = DataSaverConfig()
    var playbackModeState: PlaybackModeState = PlaybackModeState()

    fun resolveKuiperBaseUrl(preferredAddonId: String? = null): String? {
        val addons = AddonRepository.uiState.value.addons
        val candidate = addons.firstOrNull {
            it.name.contains("kuiper", ignoreCase = true) ||
                it.manifestUrl.contains("kuiper", ignoreCase = true)
        } ?: preferredAddonId?.let { id -> addons.firstOrNull { it.id == id } }
            ?: return null
        return runCatching {
            val parsed = Url(candidate.manifestUrl)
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
}
