package com.callai.audio

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import kotlinx.coroutines.*
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 16 kHz mono PCM16 capture with 20 ms callback frames.
 *
 * Used in laptop-demo mode and as supervisor mic. In SIP mode the
 * AudioBridge inside PJSIP provides far-end audio instead.
 */
class MicCapture(
    private val onFrame: (ByteArray) -> Unit,
) {
    companion object {
        const val SR = 16_000
        const val FRAME_SAMPLES = SR * 20 / 1000   // 320
        const val FRAME_BYTES = FRAME_SAMPLES * 2  // 640
    }

    private var record: AudioRecord? = null
    private var job: Job? = null
    private val running = AtomicBoolean(false)

    fun start() {
        if (running.get()) return
        val minBuf = AudioRecord.getMinBufferSize(SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val ar = AudioRecord(
            MediaRecorder.AudioSource.VOICE_COMMUNICATION,
            SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
            maxOf(minBuf, FRAME_BYTES * 4),
        )
        record = ar
        running.set(true)
        ar.startRecording()
        job = CoroutineScope(Dispatchers.IO).launch {
            val buf = ByteArray(FRAME_BYTES)
            while (running.get()) {
                var off = 0
                while (off < FRAME_BYTES) {
                    val n = ar.read(buf, off, FRAME_BYTES - off)
                    if (n <= 0) break
                    off += n
                }
                if (off == FRAME_BYTES) onFrame(buf.copyOf())
            }
        }
    }

    fun stop() {
        running.set(false)
        job?.cancel(); job = null
        try { record?.stop() } catch (_: Exception) {}
        record?.release(); record = null
    }
}
