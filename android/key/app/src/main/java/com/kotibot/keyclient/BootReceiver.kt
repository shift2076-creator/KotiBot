package com.kotibot.keyclient

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return

        if (
            action != Intent.ACTION_BOOT_COMPLETED &&
            action != Intent.ACTION_LOCKED_BOOT_COMPLETED &&
            action != Intent.ACTION_MY_PACKAGE_REPLACED
        ) return

        val prefs = context.getSharedPreferences("system_prefs", Context.MODE_PRIVATE)

        if (!prefs.getBoolean("isConfigured", false)) return

        when (prefs.getString("clientRole", "waiting") ?: "waiting") {
            "waiting" -> {
                ContextCompat.startForegroundService(
                    context,
                    Intent(context, HandshakeService::class.java)
                )
            }
            "key" -> {
                ContextCompat.startForegroundService(
                    context,
                    Intent(context, KeyPresenceService::class.java)
                )
            }
        }
    }
}