package com.nuvio.app.khanflix

import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.request.get
import io.ktor.client.request.parameter
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.serialization.Serializable

@Serializable
data class HandoffPayload(
    val targetDevice: String = "appletv-next",
    val sourceDevice: String? = "mobile",
    val tmdbId: String,
    val title: String? = null,
    val type: String,
    val season: Int? = null,
    val episode: Int? = null,
    val streamUrl: String? = null,
    val subtitleUrl: String? = null,
    val infoHash: String? = null,
    val releaseGroup: String? = null,
    val audioTrack: String? = null,
    val subtitleTrack: String? = null,
    val positionMs: Long = 0L,
)

@Serializable
data class HandoffResponse(
    val ok: Boolean = false,
    val item: HandoffPayload? = null,
)

@Serializable
data class NextEpisodeHint(
    val imdbId: String,
    val season: Int,
    val episode: Int,
    val releaseGroup: String? = null,
    val packHash: String? = null,
)

@Serializable
data class ContinuityNextResponse(
    val ok: Boolean = false,
    val nextEpisode: NextEpisodeHint? = null,
)

/** Sends and receives playback handoffs & continuity hints via Kuiper's `/api/handoff` and `/api/continuity/next`. */
class KhanFlixHandoffClient(private val httpClient: HttpClient) {
    suspend fun sendToTv(kuiperBaseUrl: String, payload: HandoffPayload): Boolean {
        val base = kuiperBaseUrl.trimEnd('/')
        if (base.isEmpty() || payload.tmdbId.isBlank()) return false
        return runCatching {
            val response = httpClient.post("$base/api/handoff") {
                contentType(ContentType.Application.Json)
                setBody(payload)
            }
            response.status.value in 200..299
        }.onFailure { if (it is CancellationException) throw it }.getOrDefault(false)
    }

    suspend fun popHandoff(kuiperBaseUrl: String, device: String = "mobile"): HandoffPayload? {
        val base = kuiperBaseUrl.trimEnd('/')
        if (base.isEmpty() || device.isBlank()) return null
        return runCatching {
            val response = httpClient.get("$base/api/handoff") {
                parameter("device", device)
            }
            if (response.status.value in 200..299) response.body<HandoffResponse>().item else null
        }.onFailure { if (it is CancellationException) throw it }.getOrNull()
    }

    suspend fun fetchNextEpisodeHint(
        kuiperBaseUrl: String,
        imdbId: String,
        viewerKey: String = "default",
    ): NextEpisodeHint? {
        val base = kuiperBaseUrl.trimEnd('/')
        if (base.isEmpty() || imdbId.isBlank()) return null
        return runCatching {
            val response = httpClient.get("$base/api/continuity/next") {
                parameter("imdbId", imdbId)
                parameter("viewerKey", viewerKey)
            }
            if (response.status.value in 200..299) response.body<ContinuityNextResponse>().nextEpisode else null
        }.onFailure { if (it is CancellationException) throw it }.getOrNull()
    }
}
