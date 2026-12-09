package com.kotibot.keyclient

import kotlin.time.Duration.Companion.seconds

object KeyClientConstants {
    const val PREFS_NAME = "system_prefs"

    const val SERVICE_NOTIFICATION_ID = 7
    const val FOREGROUND_CHANNEL_ID = "key_client_channel"
    const val ALERT_CHANNEL_ID = "key_client_alerts_v3"

    val KEY_HEARTBEAT_INTERVAL = 30.seconds
}