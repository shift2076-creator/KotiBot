package com.kotibot.keyclient

import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.*

object AppLogger {
    private var deviceID: String = ""
    private var serverIp: String = ""
    private var serverPort: Int = 5000
    private var clientRole: String = "waiting"
    private val logQueue = mutableListOf<JSONObject>()

    fun init(context: Context) {
        deviceID = "unknown"
        updateConfig(context)
    }

    fun updateConfig(context: Context) {
        val prefs = context.getSharedPreferences("system_prefs", Context.MODE_PRIVATE)
        serverIp = prefs.getString("serverIp", "") ?: ""
        serverPort = prefs.getInt("serverPort", 5000)
        clientRole = prefs.getString("clientRole", "waiting") ?: "waiting"
        // Use server-provided deviceID if available
        val serverID = prefs.getString("serverDeviceID", "") ?: ""
        if (serverID.isNotEmpty()) {
            deviceID = serverID
        }
    }

    fun i(tag: String, message: String) = log("info", tag, message)

    fun e(tag: String, message: String, tr: Throwable? = null) = log("error", tag, "$message ${tr?.stackTraceToString() ?: ""}")

    private fun log(level: String, tag: String, message: String) {
        val timestamp = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
        Log.println(when(level) {
            "info" -> Log.INFO
            "debug" -> Log.DEBUG
            "warning" -> Log.WARN
            "error" -> Log.ERROR
            else -> Log.INFO
        }, tag, message)

        val logEntry = JSONObject().apply {
            put("timestamp", timestamp)
            put("level", level)
            put("tag", tag)
            put("message", message)
            put("deviceID", deviceID)
            put("clientRole", clientRole)
        }

        synchronized(logQueue) {
            logQueue.add(logEntry)
            if (logQueue.size > 100) logQueue.removeAt(0)
        }
    }
}
