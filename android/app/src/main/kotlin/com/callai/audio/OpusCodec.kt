package com.callai.audio

/**
 * Opus codec wrapper.
 *
 * NOTE: Add a JNI Opus artifact (e.g. `io.github.theeasiestway:opus`) to
 * app/build.gradle.kts and replace the no-op below. For v0 the backend
 * accepts uncompressed PCM16 frames (FrameType.AUDIO_IN_PCM = 0x03), so
 * Opus is optional during initial bring-up.
 */
object OpusCodec {
    fun encode(pcm16: ByteArray): ByteArray = pcm16  // TODO: real encode
    fun decode(opus: ByteArray): ByteArray = opus    // TODO: real decode
}
