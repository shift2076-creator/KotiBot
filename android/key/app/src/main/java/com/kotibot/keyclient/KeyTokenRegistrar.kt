package com.kotibot.keyclient

import android.annotation.SuppressLint
import android.content.Context
import android.provider.Settings
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * Tells the server this key's Firebase installation ID so alerts reach it. It runs when the key starts or the ID
 * changes. The phone no longer reports on a timer, so the server learns nothing about where it is.
 */
object KeyTokenRegistrar {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    fun register(context: Context) {
        // The installation ID arrives in KotiBotFirebaseMessagingService.onRegistered, which saves and sends it.
        // If an earlier one is already saved, send that now.
        send(context)
        FirebaseMessaging.getInstance().register()
    }

    @SuppressLint("HardwareIds")
    fun send(context: Context) {
        val app = context.applicationContext
        val prefs = app.getSharedPreferences(KeyClientConstants.PREFS_NAME, Context.MODE_PRIVATE)

        if (prefs.getString("clientRole", "waiting") != "key") return
        if (prefs.getString("serverIp", "")?.trim().orEmpty().isEmpty()) return

        val serverID = prefs.getString("serverDeviceID", "")?.trim().orEmpty()
        val deviceID = serverID.ifEmpty {
            Settings.Secure.getString(app.contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"
        }

        scope.launch {
            try {
                KeyTelemetrySender(app, KeyAuthHandler(app) {}).sendRegular(deviceID)
            } catch (_: Exception) {
                // The token is sent again the next time the key starts.
            }
        }
    }
}
