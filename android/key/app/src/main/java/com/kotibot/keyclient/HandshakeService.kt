package com.kotibot.keyclient

import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.IntentFilter
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorManager
import android.os.BatteryManager
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import androidx.core.app.NotificationCompat
import androidx.core.content.edit
import kotlinx.coroutines.*
import kotlin.time.Duration.Companion.seconds
import org.json.JSONObject

class HandshakeService : Service() {
    private val serviceJob = SupervisorJob()
    private val serviceScope = CoroutineScope(Dispatchers.IO + serviceJob)
    private val tag = "Handshake"

    private var deviceID = ""
    private var handshakeJob: Job? = null

    override fun onCreate() {
        super.onCreate()
        @SuppressLint("HardwareIds")
        deviceID = Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        createNotificationChannel()
        val notification = NotificationCompat.Builder(this, "handshake_channel")
            .setContentTitle("KotiBot System")
            .setContentText("Awaiting server provisioning...")
            .setSmallIcon(android.R.drawable.ic_popup_sync)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(3, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(3, notification)
        }

        startHandshakeLoop()
        return START_STICKY
    }

    private fun startHandshakeLoop() {
        if (handshakeJob?.isActive == true) return
        handshakeJob = serviceScope.launch {
            val sensorManager = getSystemService(SENSOR_SERVICE) as? SensorManager
            val prefs = getSharedPreferences("system_prefs", MODE_PRIVATE)

            while (isActive) {
                try {
                    val serverIp = prefs.getString("serverIp", "")?.trim() ?: ""
                    performHandshake(serverIp, sensorManager, prefs)
                } catch (e: Exception) {
                    AppLogger.e(tag, "Handshake error: ${e.message}")
                }
                // Restored to 15s to avoid network spam as requested.
                // Immediate response is now handled by server-side SSE broadcasting.
                delay(15.seconds)
            }
        }
    }

    private suspend fun performHandshake(serverIp: String, sensorManager: SensorManager?, prefs: SharedPreferences) {
        if (serverIp.isEmpty()) return

        val hasGyro = sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE) != null
        val hasLinearAcc = sensorManager?.getDefaultSensor(Sensor.TYPE_LINEAR_ACCELERATION) != null
        val hasRotVec = sensorManager?.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR) != null ||
                        sensorManager?.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR) != null
        
        val hasDSSHW = hasGyro && hasLinearAcc && hasRotVec

        val clientName = prefs.getString(
            "requestedClientName",
            prefs.getString("clientName", "KotiBot Device")
        )
            ?.trim()
            ?.ifBlank { "KotiBot Device" }
            ?: "KotiBot Device"

        val clientRole = prefs.getString(
            "requestedClientRole",
            prefs.getString("clientRole", "waiting")
        )
            ?.trim()
            ?.ifBlank { "waiting" }
            ?: "waiting"

        val data = JSONObject().apply {
            put("deviceID", deviceID)
            put("type", "provisioning_request")
            put("clientName", clientName)
            put("clientRole", clientRole)
            put("zoneName", prefs.getString("zoneName", "") ?: "")
            put("battery", getBatteryLevel())
            put("version", appVersionName())
            put("brand", Build.BRAND)
            put("androidVersion", Build.VERSION.RELEASE)
            put("hasDSSHW", hasDSSHW)

            val inviteCode = prefs.getString("inviteCode", "").orEmpty()
            if (inviteCode.isNotEmpty()) put("inviteCode", inviteCode)
        }

        val headers = mapOf(
            "X-Device-ID" to deviceID,
            "X-Client-Role" to clientRole
        )

        val responseBody = NetworkClient.performRequest(this, "handshake", data, headers = headers)

        // The invitation code is offered once, after the server has answered.
        if (responseBody != null) {
            prefs.edit { remove("inviteCode") }
        }

        if (responseBody != null && responseBody.trim().startsWith("{")) {
            try {
                val config = JSONObject(responseBody)
                val provisioned = config.optBoolean("provisioned", false)
                val rolesArray = config.optJSONArray("clientRole")
                val roles = mutableListOf<String>()
                if (rolesArray != null) {
                    for (i in 0 until rolesArray.length()) roles.add(rolesArray.getString(i))
                } else if (config.has("clientRole")) {
                    roles.add(config.getString("clientRole"))
                }

                val func = if (provisioned && roles.isNotEmpty()) {
                    when {
                        roles.contains("KEY") -> "key"
                        else -> "waiting"
                    }
                } else {
                    "waiting"
                }

                prefs.edit(commit = true) {
                    putString("clientRole", func)
                    putString("clientName", config.optString("clientName", "KotiBot Device"))
                    putString("lastStatus", config.optString("lastStatus", "Online"))
                    putString("serverDeviceID", config.optString("deviceID", deviceID))

                    if (provisioned && func != "waiting") {
                        remove("requestedClientName")
                        remove("requestedClientRole")
                    }

                    if (config.has("serverPort")) {
                        putInt("serverPort", config.getInt("serverPort"))
                    }
                }

                if (provisioned && func != "waiting") {
                    startProvisionedServices(func)
                    stopSelf()
                }
            } catch (e: Exception) {
                AppLogger.e(tag, "Parse error: ${e.message}")
            }
        }
    }

    private fun appVersionName(): String {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                packageManager.getPackageInfo(packageName, PackageManager.PackageInfoFlags.of(0)).versionName ?: "unknown"
            } else {
                @Suppress("DEPRECATION")
                packageManager.getPackageInfo(packageName, 0).versionName ?: "unknown"
            }
        } catch (_: Exception) {
            "unknown"
        }
    }

    private fun getBatteryLevel(): Int {
        val intent = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val level = intent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = intent?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        return if (level >= 0 && scale > 0) ((level * 100f) / scale).toInt() else -1
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NOTIFICATION_SERVICE) as? NotificationManager
            manager?.createNotificationChannel(
                NotificationChannel(
                    "handshake_channel",
                    "KotiBot Handshake",
                    NotificationManager.IMPORTANCE_LOW
                ).apply {
                    setShowBadge(false)
                }
            )
        }
    }

    private fun startProvisionedServices(func: String) {
        if (func == "key") KeyTokenRegistrar.register(this)
    }

    override fun onBind(intent: Intent?): IBinder? = null
    override fun onDestroy() {
        super.onDestroy()
        serviceJob.cancel()
    }
}
