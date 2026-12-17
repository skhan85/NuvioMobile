package com.nuvio.app.khanflix

/**
 * Shared state and transition rules for Picture-in-Picture and Audio-Only background playback.
 */
data class PlaybackModeState(
    val isPipActive: Boolean = false,
    val isAudioOnly: Boolean = false,
)

object KhanFlixPlaybackModes {
    fun canEnterPip(isPlaying: Boolean, state: PlaybackModeState): Boolean =
        isPlaying && !state.isAudioOnly

    fun toggleAudioOnly(state: PlaybackModeState): PlaybackModeState =
        if (state.isAudioOnly) {
            state.copy(isAudioOnly = false)
        } else {
            state.copy(isAudioOnly = true, isPipActive = false)
        }

    fun setPipActive(state: PlaybackModeState, active: Boolean, isPlaying: Boolean): PlaybackModeState =
        if (active && !canEnterPip(isPlaying, state)) state
        else state.copy(isPipActive = active)
}
