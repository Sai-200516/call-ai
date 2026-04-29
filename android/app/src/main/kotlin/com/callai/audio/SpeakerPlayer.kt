package com.callai.audio

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/**
 * Low-latency 16 kHz mono PCM16 streaming playback.
 * Push 20 ms (640-byte) frames; player thread blocks on the queue.
 */
class SpeakerPlayer {
    companion object {
        const val SR = 16_000
        const val FRAME_BYTES = 640
    }

    private val queue = LinkedBlockingQueue<ByteArray>(50)
    private var track: AudioTrack? = null
    private val running = AtomicBoolean(false)

    fun start() {
        if (running.get()) return
        val attrs = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        val fmt = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setSampleRate(SR)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .build()
        val minBuf = AudioTrack.getMinBufferSize(SR, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        track = AudioTrack(attrs, fmt, maxOf(minBuf, FRAME_BYTES * 4),
            AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE)
        track?.play()
        running.set(true)
        thread(name = "spk-out", isDaemon = true) {
            while (running.get()) {
                val frame = queue.poll(500, java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
                track?.write(frame, 0, frame.size, AudioTrack.WRITE_BLOCKING)
            }
        }
    }

    fun push(frame: ByteArray) {
        if (queue.remainingCapacity() == 0) queue.poll()  // drop oldest on overflow
        queue.offer(frame)
    }

    fun flush() { queue.clear() }

    fun stop() {
        running.set(false)
        try { track?.stop() } catch (_: Exception) {}
        track?.release(); track = null
        queue.clear()
    }
}
