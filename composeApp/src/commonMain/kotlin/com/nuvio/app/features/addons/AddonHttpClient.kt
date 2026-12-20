package com.nuvio.app.features.addons

internal suspend fun fetchAddonResponseText(
    url: String,
    forceRefresh: Boolean = false,
    extraHeaders: Map<String, String> = emptyMap(),
): String {
    val headers = buildMap {
        if (forceRefresh) put("Cache-Control", "no-cache")
        putAll(extraHeaders)
    }
    return if (headers.isEmpty()) {
        httpGetText(url)
    } else {
        httpGetTextWithHeaders(
            url = url,
            headers = headers,
        )
    }
}
