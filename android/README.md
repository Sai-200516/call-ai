# call-ai Android app

Companion to `../backend/`. Skeleton wired for:

- **Compose UI** dialer (DialerScreen)
- **OkHttp WebSocket** to the laptop backend at `ws://127.0.0.1:8765/ws/call`
- **HMAC-SHA256** auth (must share `WS_HMAC_SECRET` with backend `.env`)
- **AudioRecord / AudioTrack** at 16 kHz mono PCM16, 20 ms frames
- **Foreground phone-call service** for survival under the OS killer
- **PJSIP pjsua2** placeholder (see `SipManagerPjsip.kt` — drop the `.aar` under `app/libs/` and follow the inline TODOs)

## Build

Requires Android Studio Koala+ (AGP 8.5+, Kotlin 2.0+, JDK 17).

```powershell
cd android
./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Then on the laptop:

```powershell
adb reverse tcp:8765 tcp:8765
```

Open the app, paste the same `WS_HMAC_SECRET` constant into `CallController.kt`, tap **Connect backend**, then **Dial** (in dev mode the local mic loops to backend without SIP).

## SIP wiring (when ready)

1. Build PJSIP for Android per <https://docs.pjsip.org/en/latest/get-started/android/build_instructions.html> with the SWIG Java/JNI bindings.
2. Drop `pjsua2.aar` (or `libpjsua2.so` + `pjsua2.jar`) into `app/libs/`.
3. Uncomment `implementation(files("libs/pjsua2.aar"))` in `app/build.gradle.kts`.
4. Replace the TODO bodies in `SipManagerPjsip.kt` with the standard `Endpoint`/`Account`/`Call` boilerplate, and bridge the `AudioMedia` custom port into `CallController.onMicFrame` / `injectFarEndPcm`.
