package com.kotibot.keyclient

import android.annotation.SuppressLint
import android.app.Service
import android.content.Intent
import android.content.SharedPreferences
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.provider.Settings
import androidx.core.content.edit
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.time.Duration.Companion.seconds
import java.util.concurrent.atomic.AtomicBoolean

class KeyPresenceService : Service() {
    private val serviceJob = SupervisorJob()
    private val serviceScope = CoroutineScope(Dispatchers.IO + serviceJob)
    private var deviceID = ""
    private var keyJob: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private val immediateSendInFlight = AtomicBoolean(false)
    private val immediateSendDirty = AtomicBoolean(false)
    private lateinit var notificationHelper: KeyNotificationHelper
    private lateinit var authHandler: KeyAuthHandler
    private lateinit var telemetrySender: KeyTelemetrySender
    private val prefListener = SharedPreferences.OnSharedPreferenceChangeListener { prefs, key ->
        when (key) {
            "fcmToken",
            "serverDeviceID" -> {
                if (!prefs.getString(key, "").isNullOrBlank()) {
                    sendKeyTelemetryNow()
                }
            }
        }
    }

    override fun onCreate() {
        super.onCreate()

        @SuppressLint("HardwareIds")
        deviceID = Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"

        notificationHelper = KeyNotificationHelper(this)
        authHandler = KeyAuthHandler(this) { stopSelf() }
        telemetrySender = KeyTelemetrySender(this, authHandler)

        getSharedPreferences(KeyClientConstants.PREFS_NAME, MODE_PRIVATE)
            .registerOnSharedPreferenceChangeListener(prefListener)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        notificationHelper.createChannels()

        val notification = notificationHelper.foregroundNotification()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                KeyClientConstants.SERVICE_NOTIFICATION_ID,
                notification,
                android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            )
        } else {
            startForeground(KeyClientConstants.SERVICE_NOTIFICATION_ID, notification)
        }

        holdWakeLock()
        refreshFcmToken()
        startKeyLoop()
        return START_STICKY
    }

    private fun updateDeviceIDFromPrefs(prefs: SharedPreferences) {
        val serverID = prefs.getString("serverDeviceID", "")?.trim().orEmpty()
        if (serverID.isNotEmpty()) deviceID = serverID
    }

    private fun startKeyLoop() {
        if (keyJob?.isActive == true) return

        keyJob = serviceScope.launch {
            val prefs = getSharedPreferences(KeyClientConstants.PREFS_NAME, MODE_PRIVATE)

            while (isActive) {
                updateDeviceIDFromPrefs(prefs)

                val serverIp = prefs.getString("serverIp", "")?.trim().orEmpty()
                val clientRole = prefs.getString("clientRole", "waiting") ?: "waiting"

                if (clientRole != "key" || serverIp.isEmpty()) {
                    delay(5.seconds)
                    continue
                }

                try {
                    holdWakeLock()
                    telemetrySender.sendRegular(deviceID)
                } catch (_: Exception) {
                    // Keep quiet. This service should not spam logs.
                }
                delay(KeyClientConstants.KEY_HEARTBEAT_INTERVAL)
            }
        }
    }

    private fun refreshFcmToken() {
        FirebaseMessaging.getInstance().token.addOnSuccessListener { token ->
            if (token.isBlank()) return@addOnSuccessListener

            getSharedPreferences(KeyClientConstants.PREFS_NAME, MODE_PRIVATE).edit {
                putString("fcmToken", token)
            }

            sendKeyTelemetryNow()
        }
    }

    private fun canSendKeyTelemetry(): Boolean {
        val prefs = getSharedPreferences(KeyClientConstants.PREFS_NAME, MODE_PRIVATE)

        updateDeviceIDFromPrefs(prefs)

        return prefs.getString("clientRole", "waiting") == "key" &&
                prefs.getString("serverIp", "")?.trim().orEmpty().isNotEmpty()
    }

    private fun sendKeyTelemetryNow() {
        if (!canSendKeyTelemetry()) return

        if (!immediateSendInFlight.compareAndSet(false, true)) {
            immediateSendDirty.set(true)
            return
        }

        serviceScope.launch {
            try {
                do {
                    immediateSendDirty.set(false)
                    holdWakeLock()
                    telemetrySender.sendRegular(deviceID)
                } while (immediateSendDirty.get() && canSendKeyTelemetry())
            } catch (_: Exception) {
                // Keep quiet.
            } finally {
                immediateSendInFlight.set(false)

                if (immediateSendDirty.get()) {
                    sendKeyTelemetryNow()
                }
            }
        }
    }

    @SuppressLint("WakelockTimeout")
    private fun holdWakeLock() {
        val pm = getSystemService(POWER_SERVICE) as PowerManager
        val lock = wakeLock ?: pm.newWakeLock(
            PowerManager.PARTIAL_WAKE_LOCK,
            "KotiBot:KeyClient"
        ).also {
            it.setReferenceCounted(false)
            wakeLock = it
        }

        if (!lock.isHeld) {
            lock.acquire()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        wakeLock?.let {
            if (it.isHeld) it.release()
        }
        wakeLock = null

        getSharedPreferences(KeyClientConstants.PREFS_NAME, MODE_PRIVATE)
            .unregisterOnSharedPreferenceChangeListener(prefListener)

        keyJob?.cancel()
        serviceJob.cancel()

        super.onDestroy()
    }
}
