package com.nuvio.app.khanflix

/**
 * Manages Wi-Fi-only offline episode queuing with a smart storage cap and 24-hour post-watched
 * auto-cleanup.
 */
data class OfflineDownloadEntry(
    val id: String,
    val seriesId: String,
    val season: Int,
    val episode: Int,
    val filePath: String,
    val sizeBytes: Long,
    val downloadedAtMs: Long,
    val watchedAtMs: Long? = null,
)

class KhanFlixOfflineManager(
    private val maxStorageBytes: Long = 10L * 1024L * 1024L * 1024L,
    private val cleanupGracePeriodMs: Long = 24L * 3600L * 1000L,
) {
    private val entries = linkedMapOf<String, OfflineDownloadEntry>()

    fun allEntries(): List<OfflineDownloadEntry> = entries.values.toList()

    fun totalUsedBytes(): Long = entries.values.sumOf { it.sizeBytes }

    fun canQueue(sizeBytes: Long, isWifi: Boolean): Boolean {
        if (!isWifi || sizeBytes <= 0L) return false
        return sizeBytes <= maxStorageBytes - totalUsedBytes()
    }

    fun add(entry: OfflineDownloadEntry, isWifi: Boolean): Boolean {
        if (!isWifi || entry.sizeBytes <= 0L) return false
        val existingBytes = entries[entry.id]?.sizeBytes ?: 0L
        if (entry.sizeBytes > maxStorageBytes - (totalUsedBytes() - existingBytes)) return false
        entries[entry.id] = entry
        return true
    }

    fun markWatched(id: String, nowMs: Long) {
        val current = entries[id] ?: return
        entries[id] = current.copy(watchedAtMs = nowMs)
    }

    fun expiredCleanupCandidates(nowMs: Long): List<OfflineDownloadEntry> =
        entries.values.filter { entry ->
            val watchedAt = entry.watchedAtMs ?: return@filter false
            nowMs - watchedAt >= cleanupGracePeriodMs
        }

    fun remove(id: String) {
        entries.remove(id)
    }
}
