package com.kotibot.keyclient

import android.annotation.SuppressLint
import android.content.Context
import android.provider.Settings
import androidx.core.content.edit
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * Tells the server this key's Firebase token so alerts reach it. It runs once when the key starts or the token
 * changes. The phone no longer reports on a timer, so the server learns nothing about where it is.
 */
object KeyTokenRegistrar {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    // FirebaseMessaging.getToken is deprecated for register() (installation IDs); moving needs a server change.
    @Suppress("DEPRECATION")
    fun register(context: Context) {
        val app = context.applicationContext

        FirebaseMessaging.getInstance().token.addOnSuccessListener { token ->
            if (token.isBlank()) return@addOnSuccessListener

            app.getSharedPreferences(KeyClientConstants.PREFS_NAME, Context.MODE_PRIVATE).edit {
                putString("fcmToken", token)
            }

            send(app)
        }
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
