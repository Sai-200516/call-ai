package com.callai.net

import okhttp3.*
import okio.ByteString
import okio.ByteString.Companion.toByteString
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * OkHttp WebSocket client to the laptop backend.
 *
 * Auth: HMAC-SHA256(secret, "$deviceId|$ts") provided as ?token= query param.
 * Sends raw binary frames (see backend FrameType protocol).
 */
class BackendSocket(
    private val baseUrl: String,
    private val deviceId: String,
    private val secret: ByteArray,
    private val onBinary: (ByteString) -> Unit,
    private val onText: (String) -> Unit = {},
) {
    private val client = OkHttpClient.Builder()
        .pingInterval(15, TimeUnit.SECONDS)
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)  // streaming
        .build()

    @Volatile private var ws: WebSocket? = null
    private val connected = AtomicBoolean(false)

    fun connect(leadId: Long? = null) {
        val ts = System.currentTimeMillis() / 1000
        val token = HmacSha256.hex(secret, "$deviceId|$ts".toByteArray())
        val sb = StringBuilder("$baseUrl/ws/call?device_id=$deviceId&ts=$ts&token=$token")
        if (leadId != null) sb.append("&lead_id=$leadId")
        val req = Request.Builder().url(sb.toString()).build()
        ws = client.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) { connected.set(true) }
            override fun onMessage(webSocket: WebSocket, bytes: ByteString) { onBinary(bytes) }
            override fun onMessage(webSocket: WebSocket, text: String) { onText(text) }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { connected.set(false) }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { connected.set(false) }
        })
    }

    fun isConnected(): Boolean = connected.get()

    fun sendBinary(bytes: ByteArray) {
        ws?.send(bytes.toByteString())
    }

    fun sendText(text: String) {
        ws?.send(text)
    }

    fun close() {
        ws?.close(1000, "bye")
        ws = null
        connected.set(false)
    }
}
