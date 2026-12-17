package com.nuvio.app.khanflix

import io.ktor.client.HttpClient
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlinx.serialization.Serializable

@Serializable
data class HandoffPayload(
    val targetDevice: String = "appletv-next",
    val tmdbId: String,
    val type: String,
    val season: Int? = null,
    val episode: Int? = null,
    val streamUrl: String? = null,
    val subtitleUrl: String? = null,
    val positionMs: Long = 0L,
)

/** Sends the currently selected title/stream to Kuiper's `/api/handoff` queue for Apple TV pickup. */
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
        }.getOrDefault(false)
    }
}
