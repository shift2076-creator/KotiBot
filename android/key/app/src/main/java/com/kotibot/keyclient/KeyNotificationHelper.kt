package com.kotibot.keyclient
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.media.AudioAttributes
import android.os.Build
import androidx.core.net.toUri

class KeyNotificationHelper(
    private val context: Context
) {
    fun createChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return

        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
        val soundUri = "android.resource://${context.packageName}/${R.raw.bell}".toUri()
        val audioAttributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()

        manager?.deleteNotificationChannel(KeyClientConstants.RETIRED_FOREGROUND_CHANNEL_ID)

        val alertChannel = NotificationChannel(
            KeyClientConstants.ALERT_CHANNEL_ID,
            "KotiBot Security Alerts",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "Security events from KotiBot cameras and sensors"
            setSound(soundUri, audioAttributes)
            enableLights(true)
            enableVibration(true)
        }

        manager?.createNotificationChannel(alertChannel)
    }
}
