package com.nuvio.app.khanflix

/**
 * Cellular data-saver policy: sends `X-Kuiper-Profile: mobile-cellular`, enforces a configurable
 * file-size cap on metered connections, and suppresses background prefetching on cellular.
 */
data class DataSaverConfig(
    val enabled: Boolean = true,
    val cellularMaxSizeGb: Double = 10.0,
    val suppressPrefetchOnCellular: Boolean = true,
)

object KhanFlixDataSaver {
    private const val BYTES_PER_GB = 1024.0 * 1024.0 * 1024.0

    fun kuiperProfileHeader(isCellular: Boolean): String =
        if (isCellular) "mobile-cellular" else "mobile-wifi"

    fun shouldAllowStream(
        sizeBytes: Long?,
        isCellular: Boolean,
        config: DataSaverConfig = DataSaverConfig(),
    ): Boolean {
        if (!config.enabled || !isCellular || sizeBytes == null || sizeBytes <= 0L) return true
        val sizeGb = sizeBytes.toDouble() / BYTES_PER_GB
        return sizeGb <= config.cellularMaxSizeGb
    }

    fun shouldPrefetch(
        isCellular: Boolean,
        config: DataSaverConfig = DataSaverConfig(),
    ): Boolean {
        if (!config.enabled || !isCellular) return true
        return !config.suppressPrefetchOnCellular
    }
}
