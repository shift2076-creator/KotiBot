package com.kotibot.keyclient

import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import org.json.JSONObject

class KeyAuthHandler(
    private val context: Context,
    private val onAuthFailed: () -> Unit
) {
    fun handleAuthFailure(response: String?): Boolean {
        if (response.isNullOrBlank()) return false

        return try {
            val error = JSONObject(response).optString("error", "")
            val authErrors = setOf(
                "device_key_required",
                "missing_signature_headers",
                "unknown_device_key",
                "bad_signature",
                "body_hash_mismatch",
                "timestamp_out_of_range",
                "replay_detected"
            )

            if (!authErrors.contains(error)) return false

            val prefs = context.getSharedPreferences(KeyClientConstants.PREFS_NAME, Context.MODE_PRIVATE)
            NetworkClient.clearDeviceCredentialsForReenrollment(context)
            prefs.edit(commit = true) {
                putString("clientRole", "waiting")
            }

            AppLogger.e("KeyClient", "Device auth failed: $error. Returning to handshake.")

            ContextCompat.startForegroundService(
                context,
                Intent(context, HandshakeService::class.java)
            )

            onAuthFailed()
            true
        } catch (_: Exception) {
            false
        }
    }
}
