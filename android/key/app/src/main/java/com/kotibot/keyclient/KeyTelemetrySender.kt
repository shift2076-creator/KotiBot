package com.kotibot.keyclient

import android.content.Context
import android.content.SharedPreferences
import android.os.BatteryManager
import android.os.Build
import org.json.JSONObject

class KeyTelemetrySender(
    private val context: Context,
    private val authHandler: KeyAuthHandler
) {
    private val prefs: SharedPreferences = context.getSharedPreferences(
        KeyClientConstants.PREFS_NAME,
        Context.MODE_PRIVATE
    )

    suspend fun sendRegular(deviceID: String) {
        val fcmToken = prefs.getString("fcmToken", "")?.trim().orEmpty()

        val payload = JSONObject().apply {
            put("type", "key_telemetry")
            put("deviceID", deviceID)
            put("clientRole", "key")
            put("battery", getBatteryLevel())
            put("version", appVersionName())
            put("brand", Build.BRAND)
            put("androidVersion", Build.VERSION.RELEASE)
            put(
                "heartbeatIntervalMs",
                KeyClientConstants.KEY_HEARTBEAT_INTERVAL.inWholeMilliseconds
            )

            if (fcmToken.isNotBlank()) {
                put("fcmToken", fcmToken)
            }
        }

        val response = NetworkClient.sendTelemetry(
            context,
            deviceID,
            "key",
            payload,
            connectTimeoutMs = 2500,
            readTimeoutMs = 2500
        )

        authHandler.handleAuthFailure(response)
    }

    private fun getBatteryLevel(): Int {
        val batteryManager = context.getSystemService(Context.BATTERY_SERVICE) as BatteryManager
        return batteryManager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
    }

    private fun appVersionName(): String {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                context.packageManager.getPackageInfo(context.packageName, android.content.pm.PackageManager.PackageInfoFlags.of(0)).versionName ?: "unknown"
            } else {
                @Suppress("DEPRECATION")
                context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "unknown"
            }
        } catch (_: Exception) {
            "unknown"
        }
    }
}