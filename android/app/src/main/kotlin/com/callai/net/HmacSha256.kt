package com.callai.net

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

object HmacSha256 {
    fun hex(key: ByteArray, msg: ByteArray): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        val sig = mac.doFinal(msg)
        val sb = StringBuilder(sig.size * 2)
        for (b in sig) sb.append(String.format("%02x", b))
        return sb.toString()
    }
}
