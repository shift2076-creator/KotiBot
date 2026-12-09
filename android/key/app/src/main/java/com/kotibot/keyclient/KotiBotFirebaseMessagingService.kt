package com.kotibot.keyclient

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import androidx.core.net.toUri
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage

class KotiBotFirebaseMessagingService : FirebaseMessagingService() {
    private val alertChannelId = "key_client_alerts_v3"

    // Firebase replaced onNewToken with onRegistered (installation IDs) in firebase-messaging 25.1.0; moving needs a server change.
    @Suppress("OVERRIDE_DEPRECATION", "DEPRECATION")
    override fun onNewToken(token: String) {
        super.onNewToken(token)

        if (token.isBlank()) return

        getSharedPreferences("system_prefs", MODE_PRIVATE).edit {
            putString("fcmToken", token)
        }

        KeyTokenRegistrar.send(applicationContext)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        super.onMessageReceived(message)

        val title = message.notification?.title
            ?: message.data["title"]
            ?: "KotiBot Alert"

        val body = message.notification?.body
            ?: message.data["body"]
            ?: title

        showNotification(title, body)
    }

    private fun showNotification(title: String, body: String) {
        if (
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }

        val soundUri = "android.resource://$packageName/${R.raw.bell}".toUri()
        val notifyId = "${System.currentTimeMillis()}:$title:$body".hashCode()

        val notification = NotificationCompat.Builder(this, alertChannelId)
            .setContentTitle(title)
            .setContentText(body)
            .setSmallIcon(android.R.drawable.ic_dialog_alert)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setSound(soundUri)
            .setDefaults(NotificationCompat.DEFAULT_VIBRATE or NotificationCompat.DEFAULT_LIGHTS)
            .setOnlyAlertOnce(false)
            .setAutoCancel(true)
            .build()

        NotificationManagerCompat.from(this).notify(notifyId, notification)
    }
}