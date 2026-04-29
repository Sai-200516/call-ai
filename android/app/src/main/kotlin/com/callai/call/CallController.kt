package com.callai.call

import android.content.Context
import android.content.Intent
import com.callai.audio.MicCapture
import com.callai.audio.OpusCodec
import com.callai.audio.SpeakerPlayer
import com.callai.net.BackendSocket
import com.callai.net.Framing
import okio.ByteString
import java.util.concurrent.atomic.AtomicInteger

/**
 * Glues SIP audio (or local mic loopback for dev) to the laptop backend
 * over a binary WebSocket.
 *
 * v0 dev mode: uses local MicCapture / SpeakerPlayer (no SIP). When
 * SipManagerPjsip is wired, replace mic/speaker with AudioBridge that
 * reads from PJSIP's AudioMedia port.
 */
class CallController(private val ctx: Context) {

    // Configure these from settings UI. For local-tether dev, leave defaults.
    private val deviceId = "phone-001"
    private val secret: ByteArray = "change-me-32-bytes-for-prod-use!".toByteArray()  // == backend WS_HMAC_SECRET

    private var backend: BackendSocket? = null
    private val mic = MicCapture { onMicFrame(it) }
    private val spk = SpeakerPlayer()
    private val seq = AtomicInteger(0)
    private var sip: SipManagerPjsip? = null

    fun connectBackend(baseUrl: String) {
        backend?.close()
        backend = BackendSocket(
            baseUrl = baseUrl,
            deviceId = deviceId,
            secret = secret,
            onBinary = ::onWsBinary,
        ).also { it.connect(leadId = null) }
        spk.start()
    }

    fun dial(sipUri: String) {
        ctx.startService(Intent(ctx, CallService::class.java))
        // PJSIP path (preferred for real cellular VoIP):
        if (sip == null) sip = SipManagerPjsip(ctx)
        sip?.makeCall(sipUri,
            onFarEndPcm = { onMicFrame(it) },        // far end -> backend STT
            playPcmToFarEnd = { /* AudioBridge writes to PJSIP port */ }
        )
        // Dev/laptop fallback: also start local mic so you can talk into
        // the phone and hear TTS even without a SIP server.
        mic.start()
    }

    fun hangup() {
        sip?.hangup()
        mic.stop()
        spk.stop()
        backend?.close(); backend = null
        ctx.stopService(Intent(ctx, CallService::class.java))
    }

    // --- audio plumbing ---------------------------------------------------

    private fun onMicFrame(pcm16: ByteArray) {
        // For v0 we send raw PCM (AUDIO_IN_PCM = 0x03). Switch to Opus once
        // OpusCodec is implemented.
        val ws = backend ?: return
        val frame = Framing.pack(Framing.AUDIO_IN_PCM, seq.getAndIncrement(),
            (System.currentTimeMillis() and 0xFFFFFFFF).toInt(), pcm16)
        ws.sendBinary(frame)
    }

    private fun onWsBinary(bytes: ByteString) {
        val f = Framing.unpack(bytes.toByteArray())
        when (f.type) {
            Framing.AUDIO_OUT_PCM -> {
                spk.push(f.payload)
                sip?.injectFarEndPcm(f.payload)  // also feed back to SIP peer
            }
            Framing.AUDIO_OUT_OPUS -> {
                val pcm = OpusCodec.decode(f.payload)
                spk.push(pcm)
                sip?.injectFarEndPcm(pcm)
            }
        }
    }
}
