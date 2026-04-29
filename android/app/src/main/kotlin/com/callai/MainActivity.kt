package com.callai

import android.Manifest
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.callai.call.CallController
import com.callai.net.BackendSocket

class MainActivity : ComponentActivity() {
    private lateinit var controller: CallController

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Request mic permission once at launch.
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { }
            .launch(arrayOf(
                Manifest.permission.RECORD_AUDIO,
                Manifest.permission.MANAGE_OWN_CALLS,
            ))

        controller = CallController(applicationContext)

        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    DialerScreen(controller)
                }
            }
        }
    }
}

@Composable
fun DialerScreen(controller: CallController) {
    var sipUri by remember { mutableStateOf("sip:test@127.0.0.1") }
    var backendUrl by remember { mutableStateOf("ws://127.0.0.1:8765") }
    var status by remember { mutableStateOf("idle") }

    Column(modifier = Modifier.padding(20.dp)) {
        Text("call-ai", style = MaterialTheme.typography.headlineMedium)
        Spacer(Modifier.height(12.dp))
        OutlinedTextField(value = backendUrl, onValueChange = { backendUrl = it }, label = { Text("Backend URL") }, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(value = sipUri, onValueChange = { sipUri = it }, label = { Text("SIP URI to call") }, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(16.dp))
        Row {
            Button(onClick = {
                controller.connectBackend(backendUrl)
                status = "connecting"
            }) { Text("Connect backend") }
            Spacer(Modifier.width(8.dp))
            Button(onClick = {
                controller.dial(sipUri)
                status = "dialing $sipUri"
            }) { Text("Dial") }
            Spacer(Modifier.width(8.dp))
            Button(onClick = {
                controller.hangup()
                status = "idle"
            }) { Text("Hangup") }
        }
        Spacer(Modifier.height(12.dp))
        Text("Status: $status")
    }
}
