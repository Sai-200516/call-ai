package com.callai.call

import android.content.Context

/**
 * PJSIP pjsua2 wrapper SKELETON.
 *
 * Steps to wire this up (one-time):
 *   1. Build PJSIP for Android (arm64-v8a, armeabi-v7a) with --enable-shared,
 *      and the Java/JNI swig bindings (see https://docs.pjsip.org/).
 *   2. Drop the resulting `pjsua2.aar` (or libs + .jar) under android/app/libs/.
 *   3. Uncomment the `implementation(files("libs/pjsua2.aar"))` line in
 *      app/build.gradle.kts.
 *   4. Replace the stub bodies below with the standard pjsua2 boilerplate:
 *
 *      Endpoint ep = new Endpoint();
 *      ep.libCreate();
 *      EpConfig cfg = new EpConfig(); ep.libInit(cfg);
 *      ep.transportCreate(pjsip_transport_type_e.PJSIP_TRANSPORT_UDP, new TransportConfig());
 *      ep.libStart();
 *      MyAccount acc = new MyAccount(); acc.create(accCfg);
 *      MyCall call = new MyCall(acc, -1); call.makeCall(uri, new CallOpParam(true));
 *
 *      Then subclass Call and override onCallMediaState() to grab the
 *      AudioMedia (custom port) and bridge frames into [onFarEndPcm].
 *
 * Until then this class is a no-op so the app builds and the local
 * mic/speaker dev path works.
 */
class SipManagerPjsip(private val ctx: Context) {

    fun makeCall(uri: String,
                 onFarEndPcm: (ByteArray) -> Unit,
                 playPcmToFarEnd: (ByteArray) -> Unit) {
        // TODO: pjsua2 makeCall + AudioBridge wiring.
    }

    /** Push 16 kHz PCM16 into the SIP outbound stream so the remote party hears the AI. */
    fun injectFarEndPcm(pcm16: ByteArray) {
        // TODO: AudioBridge writes into the AudioMedia port.
    }

    fun hangup() {
        // TODO: call.hangup(); ep.libDestroy();
    }
}
