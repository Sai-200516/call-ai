package com.callai.net

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Wire frame: [type:1B][seq:4B BE][ts:4B BE][payload:N]
 *
 * Mirrors backend/app/ws/framing.py
 */
object Framing {
    const val AUDIO_IN_OPUS: Byte = 0x01
    const val AUDIO_OUT_OPUS: Byte = 0x02
    const val AUDIO_IN_PCM: Byte = 0x03
    const val AUDIO_OUT_PCM: Byte = 0x04
    const val CONTROL: Byte = 0x10

    fun pack(type: Byte, seq: Int, tsMs: Int, payload: ByteArray): ByteArray {
        val out = ByteArray(9 + payload.size)
        val bb = ByteBuffer.wrap(out).order(ByteOrder.BIG_ENDIAN)
        bb.put(type)
        bb.putInt(seq)
        bb.putInt(tsMs)
        bb.put(payload)
        return out
    }

    data class Frame(val type: Byte, val seq: Int, val tsMs: Int, val payload: ByteArray)

    fun unpack(buf: ByteArray): Frame {
        require(buf.size >= 9) { "short frame" }
        val bb = ByteBuffer.wrap(buf).order(ByteOrder.BIG_ENDIAN)
        val t = bb.get()
        val seq = bb.int
        val ts = bb.int
        val payload = ByteArray(buf.size - 9)
        bb.get(payload)
        return Frame(t, seq, ts, payload)
    }
}
