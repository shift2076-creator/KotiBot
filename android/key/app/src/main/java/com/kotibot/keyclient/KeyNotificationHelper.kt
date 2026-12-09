package com.kotibot.keyclient
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.media.AudioAttributes
import android.os.Build
import androidx.core.app.NotificationCompat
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

        manager?.createNotificationChannel(
            NotificationChannel(
                KeyClientConstants.FOREGROUND_CHANNEL_ID,
                "KotiBot Key",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                setShowBadge(false)
            }
        )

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

    fun foregroundNotification(): Notification {
        return NotificationCompat.Builder(context, KeyClientConstants.FOREGROUND_CHANNEL_ID)
            .setContentTitle("KotiBot Key")
            .setContentText("Presence awareness active")
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setOngoing(true)
            .build()
    }
}
