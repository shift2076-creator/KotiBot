package com.kotibot.keyclient

import android.content.Context
import android.content.Context.MODE_PRIVATE
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import android.util.Log
import android.webkit.CookieManager
import androidx.core.content.edit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.nio.ByteBuffer
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.Mac
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

object NetworkClient {
    private const val DASHBOARD_BASE_URL = "https://kotibot.app"
    @Volatile
    private var pendingEnrollmentToken = ""
    private val ENROLLMENT_PATHS = setOf(
        "handshake",
        "api/handshake",
        "client-handshake"
    )
    // Removed the global Mutex and single-threaded dispatcher to allow concurrent requests.
    // This prevents high-bandwidth requests (like video/frame uploads) from blocking
    // critical low-latency requests (like handshakes and telemetry).

    init {
        // Allow the Android OS to manage a proper connection pool.
        System.setProperty("http.keepAlive", "true")
    }

    private object SecureCredentialStore {
        private const val TAG = "KotiBotSecureStore"
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val KEY_ALIAS = "kotibot_control_credentials_aes_v1"
        private const val PREFS_NAME = "kotibot_secure_credentials_v1"
        private const val BLOB_PREF = "encrypted_state"
        private const val LEGACY_PREFS_NAME = "secure_prefs"
        private const val LEGACY_MASTER_KEY_ALIAS = "_androidx_security_master_key_"
        private const val CIPHER_TRANSFORMATION = "AES/GCM/NoPadding"
        private const val GCM_TAG_BITS = 128
        private const val BLOB_VERSION = 1
        private const val EXPECTED_GCM_IV_BYTES = 12
        private const val MINIMUM_GCM_CIPHERTEXT_BYTES = 16
        private const val ENROLLMENT_TOKEN = "KotiEnrollmentToken"
        private const val KEY_ID = "KotiKeyID"
        private const val KEY_SECRET = "KotiKeySecret"

        data class DeviceCredentials(
            val keyID: String,
            val secret: String
        )

        private val lock = Any()

        @Volatile
        private var legacyCleanupComplete = false

        fun enrollmentToken(context: Context): String = synchronized(lock) {
            readStateLocked(context)
                ?.optString(ENROLLMENT_TOKEN, "")
                ?.trim()
                .orEmpty()
        }

        fun deviceCredentials(context: Context): DeviceCredentials? = synchronized(lock) {
            val state = readStateLocked(context) ?: return@synchronized null
            val keyID = state.optString(KEY_ID, "").trim()
            val secret = state.optString(KEY_SECRET, "").trim()

            if (keyID.isEmpty() || secret.isEmpty()) {
                null
            } else {
                DeviceCredentials(keyID, secret)
            }
        }

        fun storeEnrollmentToken(
            context: Context,
            token: String
        ): Boolean {
            val cleanToken = token.trim()
            if (cleanToken.isEmpty()) return false

            val stored = mutate(context) { state ->
                state.put(ENROLLMENT_TOKEN, cleanToken)
            }
            if (stored) {
                Log.i(TAG, "Protected enrollment state ready")
            }
            return stored
        }

        fun storeDeviceCredentials(
            context: Context,
            keyID: String,
            secret: String
        ): Boolean {
            val cleanKeyID = keyID.trim()
            val cleanSecret = secret.trim()
            if (cleanKeyID.isEmpty() || cleanSecret.isEmpty()) return false

            val stored = mutate(context) { state ->
                state.put(KEY_ID, cleanKeyID)
                state.put(KEY_SECRET, cleanSecret)
                state.remove(ENROLLMENT_TOKEN)
            }
            if (stored) {
                Log.i(TAG, "Protected device credentials ready")
            }
            return stored
        }

        fun clearDeviceCredentials(context: Context): Boolean = mutate(context) { state ->
            state.remove(KEY_ID)
            state.remove(KEY_SECRET)
        }

        fun finishLegacyCleanup(context: Context): Boolean = synchronized(lock) {
            if (legacyCleanupComplete) return@synchronized true

            val state = readStateLocked(context) ?: return@synchronized false
            val hasToken = state.optString(ENROLLMENT_TOKEN, "").isNotBlank()
            val hasCredentials = (
                state.optString(KEY_ID, "").isNotBlank() &&
                    state.optString(KEY_SECRET, "").isNotBlank()
            )

            if (!hasToken && !hasCredentials) return@synchronized false

            return@synchronized try {
                context.applicationContext.deleteSharedPreferences(
                    LEGACY_PREFS_NAME
                )

                val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply {
                    load(null)
                }
                if (keyStore.containsAlias(LEGACY_MASTER_KEY_ALIAS)) {
                    keyStore.deleteEntry(LEGACY_MASTER_KEY_ALIAS)
                }

                legacyCleanupComplete = true
                Log.i(TAG, "Retired AndroidX credential store removed")
                true
            } catch (_: Exception) {
                Log.e(TAG, "Retired AndroidX credential store could not be removed")
                false
            }
        }

        private fun mutate(
            context: Context,
            update: (JSONObject) -> Unit
        ): Boolean = synchronized(lock) {
            val state = readStateLocked(context) ?: return@synchronized false
            update(state)
            writeStateLocked(context, state)
        }

        private fun readStateLocked(context: Context): JSONObject? {
            val encoded = securePrefs(context).getString(BLOB_PREF, "").orEmpty()
            if (encoded.isBlank()) return JSONObject()

            return try {
                val packed = Base64.decode(encoded, Base64.NO_WRAP)
                if (packed.size < 2) {
                    throw IllegalStateException("invalid protected blob")
                }

                val buffer = ByteBuffer.wrap(packed)
                val version = buffer.get().toInt() and 0xff
                val ivLength = buffer.get().toInt() and 0xff

                if (
                    version != BLOB_VERSION ||
                    ivLength != EXPECTED_GCM_IV_BYTES ||
                    buffer.remaining() < ivLength + MINIMUM_GCM_CIPHERTEXT_BYTES
                ) {
                    throw IllegalStateException("invalid protected blob")
                }

                val iv = ByteArray(ivLength)
                buffer.get(iv)
                val ciphertext = ByteArray(buffer.remaining())
                buffer.get(ciphertext)

                val cipher = Cipher.getInstance(CIPHER_TRANSFORMATION)
                cipher.init(
                    Cipher.DECRYPT_MODE,
                    getOrCreateKey(),
                    GCMParameterSpec(GCM_TAG_BITS, iv)
                )
                cipher.updateAAD(aad(context))

                JSONObject(
                    cipher.doFinal(ciphertext).toString(Charsets.UTF_8)
                )
            } catch (_: Exception) {
                Log.e(TAG, "Protected credential state could not be decrypted")
                null
            }
        }

        private fun writeStateLocked(
            context: Context,
            state: JSONObject
        ): Boolean {
            return try {
                val cipher = Cipher.getInstance(CIPHER_TRANSFORMATION)
                cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
                cipher.updateAAD(aad(context))

                val plaintext = state.toString().toByteArray(Charsets.UTF_8)
                val ciphertext = cipher.doFinal(plaintext)
                val iv = cipher.iv

                if (iv.size != EXPECTED_GCM_IV_BYTES) {
                    throw IllegalStateException("unexpected GCM IV length")
                }

                val packed = ByteBuffer
                    .allocate(2 + iv.size + ciphertext.size)
                    .put(BLOB_VERSION.toByte())
                    .put(iv.size.toByte())
                    .put(iv)
                    .put(ciphertext)
                    .array()

                val committed = securePrefs(context)
                    .edit()
                    .putString(
                        BLOB_PREF,
                        Base64.encodeToString(packed, Base64.NO_WRAP)
                    )
                    .commit()

                if (!committed) {
                    Log.e(TAG, "Protected credential state could not be committed")
                }

                committed
            } catch (_: Exception) {
                Log.e(TAG, "Protected credential state could not be encrypted")
                false
            }
        }

        private fun securePrefs(context: Context) =
            context.applicationContext.getSharedPreferences(
                PREFS_NAME,
                Context.MODE_PRIVATE
            )

        private fun aad(context: Context): ByteArray =
            "${context.packageName}:$PREFS_NAME:$BLOB_PREF"
                .toByteArray(Charsets.UTF_8)

        private fun getOrCreateKey(): SecretKey {
            val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply {
                load(null)
            }
            val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
            if (existing != null) return existing

            val keyGenerator = KeyGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_AES,
                ANDROID_KEYSTORE
            )
            keyGenerator.init(
                KeyGenParameterSpec.Builder(
                    KEY_ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT or
                        KeyProperties.PURPOSE_DECRYPT
                )
                    .setKeySize(256)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setRandomizedEncryptionRequired(true)
                    .build()
            )
            return keyGenerator.generateKey()
        }
    }

    private data class ServerAddress(
        val scheme: String,
        val host: String,
        val port: Int?,
        val explicitPort: Boolean
    )

    private fun getServerAddress(context: Context): ServerAddress? {
        val prefs = context.getSharedPreferences("system_prefs", MODE_PRIVATE)

        val raw = prefs.getString("serverIp", "")?.trim().orEmpty()
        if (raw.isEmpty()) return null

        val hasScheme = raw.startsWith("http://", ignoreCase = true) ||
                raw.startsWith("https://", ignoreCase = true)

        val scheme = when {
            raw.startsWith("https://", ignoreCase = true) -> "https"
            raw.startsWith("http://", ignoreCase = true) -> "http"
            raw.equals("kotibot.app", ignoreCase = true) -> "https"
            raw.equals("www.kotibot.app", ignoreCase = true) -> "https"
            else -> "http"
        }

        val defaultPort = when (scheme) {
            "https" -> 443
            else -> prefs.getInt("serverPort", 5000)
        }

        val normalized = raw
            .removePrefix("http://")
            .removePrefix("https://")
            .substringBefore("/")
            .trim()

        if (normalized.isEmpty()) return null

        val host: String
        val port: Int?
        val explicitPort: Boolean

        if (normalized.count { it == ':' } == 1 && !normalized.startsWith("[")) {
            host = normalized.substringBefore(":").trim()
            port = normalized.substringAfter(":").toIntOrNull() ?: defaultPort
            explicitPort = true
        } else {
            host = normalized.trim('[', ']')
            port = if (scheme == "https") null else defaultPort
            explicitPort = false
        }

        if (host.isEmpty()) return null

        return ServerAddress(
            scheme = scheme,
            host = host,
            port = port,
            explicitPort = explicitPort || !hasScheme && scheme == "http"
        )
    }

    private fun buildServerUrl(context: Context, path: String): URL? {
        val address = getServerAddress(context) ?: return null
        val cleanPath = path.removePrefix("/")

        val portPart = when {
            address.port == null -> ""
            address.scheme == "https" && address.port == 443 && !address.explicitPort -> ""
            address.scheme == "http" && address.port == 80 && !address.explicitPort -> ""
            else -> ":${address.port}"
        }

        return URL("${address.scheme}://${address.host}$portPart/$cleanPath")
    }

    private fun normalizedPath(path: String): String = path.trim().removePrefix("/")

    private fun isEnrollmentPath(path: String): Boolean = normalizedPath(path) in ENROLLMENT_PATHS

    private fun enrollmentToken(context: Context): String {
        val cached = pendingEnrollmentToken.trim()
        if (cached.isNotEmpty()) return cached

        val stored = SecureCredentialStore.enrollmentToken(context)

        if (stored.isNotEmpty()) {
            pendingEnrollmentToken = stored
            SecureCredentialStore.finishLegacyCleanup(context)
        }

        return stored
    }

    private fun storeEnrollmentToken(
        context: Context,
        token: String
    ) {
        val cleanToken = token.trim()
        if (cleanToken.isEmpty()) return

        // Keep the one-time token available to the running handshake loop
        // even if Android delays or rejects the protected preference write.
        pendingEnrollmentToken = cleanToken

        val committed = SecureCredentialStore.storeEnrollmentToken(
            context,
            cleanToken
        )

        if (!committed) {
            Log.e(
                "NetworkClient",
                "Enrollment token could not be committed to protected storage"
            )
        } else {
            SecureCredentialStore.finishLegacyCleanup(context)
        }
    }

    private fun storeDeviceCredentials(
        context: Context,
        keyID: String,
        secret: String
    ): Boolean {
        if (keyID.isBlank() || secret.isBlank()) return false

        val committed = SecureCredentialStore.storeDeviceCredentials(
            context,
            keyID,
            secret
        )

        if (committed) {
            pendingEnrollmentToken = ""
            SecureCredentialStore.finishLegacyCleanup(context)
        } else {
            Log.e(
                "NetworkClient",
                "Device credentials could not be committed to protected storage"
            )
        }

        return committed
    }

    private fun enrollmentPayload(
        payload: JSONObject,
        token: String
    ): JSONObject {
        if (
            token.isEmpty() ||
            payload.optString("enrollmentToken", "").isNotBlank()
        ) {
            return payload
        }

        return JSONObject(payload.toString()).apply {
            put("enrollmentToken", token)
        }
    }

    private fun buildRequestUrl(context: Context, path: String): URL? {
        val cleanPath = normalizedPath(path)

        return if (isEnrollmentPath(cleanPath)) {
            URL("$DASHBOARD_BASE_URL/$cleanPath")
        } else {
            buildServerUrl(context, cleanPath)
        }
    }

    suspend fun requestKeyClientDashboardSession(
        context: Context,
        deviceID: String
    ): Boolean = withContext(Dispatchers.IO) {
        val cleanDeviceID = deviceID.trim()
        if (cleanDeviceID.isEmpty()) return@withContext false

        val path = "api/security/keyclient-session"
        val url = URL("$DASHBOARD_BASE_URL/$path")

        val payload = JSONObject().apply {
            put("deviceID", cleanDeviceID)
            put("type", "keyclient_dashboard_session")
        }

        val body = payload.toString().toByteArray(Charsets.UTF_8)
        val headers = mapOf(
            "X-Device-ID" to cleanDeviceID,
            "X-Client-Role" to "key"
        )

        var conn: HttpURLConnection? = null

        try {
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                connectTimeout = 3000
                readTimeout = 3000
                setFixedLengthStreamingMode(body.size)
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("Connection", "keep-alive")
                setRequestProperty("Accept-Charset", "UTF-8")
                headers.forEach { (k, v) -> setRequestProperty(k, v) }
                addkotiSignatureHeaders(context, this, path, body, headers)
            }

            conn.outputStream.use { os ->
                os.write(body)
                os.flush()
            }

            val responseCode = conn.responseCode
            val response = if (responseCode in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else {
                conn.errorStream?.bufferedReader()?.use { it.readText() }
            }

            if (response != null && response.trim().startsWith("{")) {
                handleServerConfig(context, response)
            }

            if (responseCode !in 200..299) {
                Log.e("NetworkClient", "Dashboard session failed: $responseCode $response")
                return@withContext false
            }

            val cookies = conn.headerFields
                .filterKeys { it?.equals("Set-Cookie", ignoreCase = true) == true }
                .values
                .flatten()
                .filter { it.isNotBlank() }

            if (cookies.isNotEmpty()) {
                withContext(Dispatchers.Main) {
                    val cookieManager = CookieManager.getInstance()

                    cookies.forEach { cookie ->
                        cookieManager.setCookie(DASHBOARD_BASE_URL, cookie)
                    }

                    cookieManager.flush()
                }
            }

            true
        } catch (e: Exception) {
            Log.e("NetworkClient", "Dashboard session request failed: ${e.message}")
            false
        } finally {
            conn?.disconnect()
        }
    }

    suspend fun sendTelemetry(
        context: Context,
        deviceID: String,
        clientRole: String,
        payload: JSONObject,
        connectTimeoutMs: Int = 2500,
        readTimeoutMs: Int = 2500
    ): String? {
        payload.put("deviceID", deviceID)
        payload.put("clientRole", clientRole)

        return performRequest(
            context,
            "telemetry",
            payload,
            headers = mapOf(
                "X-Device-ID" to deviceID,
                "X-Client-Role" to clientRole
            ),
            connectTimeoutMs = connectTimeoutMs,
            readTimeoutMs = readTimeoutMs
        )
    }


    suspend fun performRequest(
        context: Context,
        path: String,
        payload: Any, // JSONObject or ByteArray
        contentType: String = "application/json",
        headers: Map<String, String> = emptyMap(),
        connectTimeoutMs: Int = 3000,
        readTimeoutMs: Int = 3000
    ): String? = withContext(Dispatchers.IO) {
        val cleanPath = normalizedPath(path)
        val enrollmentRequest = isEnrollmentPath(cleanPath)
        val url = buildRequestUrl(context, cleanPath) ?: return@withContext null
        val enrollmentToken = if (enrollmentRequest) {
            enrollmentToken(context)
        } else {
            ""
        }

        if (enrollmentRequest && !url.protocol.equals("https", ignoreCase = true)) {
            return@withContext null
        }

        var conn: HttpURLConnection? = null
        try {
            val body = when (payload) {
                is JSONObject -> {
                    val requestPayload = if (enrollmentRequest) {
                        enrollmentPayload(payload, enrollmentToken)
                    } else {
                        payload
                    }

                    requestPayload.toString().toByteArray(Charsets.UTF_8)
                }
                is ByteArray -> payload
                else -> throw IllegalArgumentException("Unsupported payload type")
            }

            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                connectTimeout = connectTimeoutMs
                readTimeout = readTimeoutMs
                setFixedLengthStreamingMode(body.size)
                setRequestProperty("Content-Type", contentType)
                setRequestProperty("Connection", "keep-alive")
                setRequestProperty("Accept-Charset", "UTF-8")
                if (enrollmentRequest) {
                    instanceFollowRedirects = false
                }
                headers.forEach { (k, v) -> setRequestProperty(k, v) }
                if (enrollmentRequest) {
                    addEnrollmentHeader(this, enrollmentToken)
                }
                addkotiSignatureHeaders(context, this, cleanPath, body, headers)
            }

            conn.outputStream.use { os ->
                os.write(body)
                os.flush()
            }

            val responseCode = conn.responseCode
            val response = if (responseCode in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else {
                conn.errorStream?.bufferedReader()?.use { it.readText() }
            }

            if (response != null && response.trim().startsWith("{")) {
                handleServerConfig(
                    context,
                    response,
                    acceptEnrollmentToken = (
                        enrollmentRequest && responseCode in 200..299
                    )
                )
            }

            return@withContext response
        } catch (e: Exception) {
            Log.e("NetworkClient", "POST $url failed: ${e.message}")
            null
        } finally {
            conn?.disconnect()
        }
    }


    fun handleServerConfig(
        context: Context,
        response: String,
        acceptEnrollmentToken: Boolean = false
    ) {
        try {
            val json = JSONObject(response)
            val prefs = context.getSharedPreferences("system_prefs", MODE_PRIVATE)
            val kotiKeyID = json.optString(
                "kotiKeyID",
                json.optString("KotiKeyID", "")
            )
            val kotiKeySecret = json.optString(
                "kotiKeySecret",
                json.optString("KotiKeySecret", "")
            )
            val enrollmentToken = if (
                acceptEnrollmentToken &&
                !json.optBoolean("provisioned", true) &&
                json.optBoolean("enrollmentPending", false)
            ) {
                json.optString("enrollmentToken", "").trim()
            } else {
                ""
            }

            if (enrollmentToken.isNotBlank()) {
                storeEnrollmentToken(context, enrollmentToken)
            }

            val credentialsStored = storeDeviceCredentials(
                context,
                kotiKeyID,
                kotiKeySecret
            )

            prefs.edit {
                if (json.has("clientRole")) {
                    val rolesArray = json.optJSONArray("clientRole")
                    val roles = mutableListOf<String>()
                    if (rolesArray != null) {
                        for (i in 0 until rolesArray.length()) roles.add(rolesArray.getString(i))
                    } else {
                        val singleRole = json.optString("clientRole", "")
                        if (singleRole.isNotEmpty()) roles.add(singleRole)
                    }
                    if (roles.isNotEmpty()) {
                        val normalizedRoles = roles
                            .map { it.trim().uppercase() }
                            .filter { it.isNotEmpty() }

                        val mappedRole = when {
                            normalizedRoles.contains("KEY") -> "key"
                            else -> null
                        }

                        if (mappedRole != null && mappedRole != prefs.getString("clientRole", "")) {
                            putString("clientRole", mappedRole)
                        }
                    }
                }

                if (json.has("deviceID")) {
                    val serverDeviceID = json.optString("deviceID", "").trim()
                    if (serverDeviceID.isNotEmpty() && serverDeviceID != prefs.getString("serverDeviceID", "")) {
                        putString("serverDeviceID", serverDeviceID)
                    }
                }

                if (credentialsStored) {
                    // Clean up legacy plain-text storage only after the
                    // protected credential pair is committed successfully.
                    remove("KotiKeyID")
                    remove("KotiKeySecret")
                }

                if (json.optInt("requestHeartbeat", 0) == 1) {
                    putLong("lastHeartbeatRequest", System.currentTimeMillis())
                }
            }
        } catch (e: Exception) {
            Log.e("NetworkClient", "Config parse error: ${e.message}")
        }
    }

    private fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return digest.joinToString("") { "%02x".format(it) }
    }

    private fun hmacSha256Base64Url(secret: String, bytes: ByteArray): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(secret.toByteArray(Charsets.UTF_8), "HmacSHA256"))

        return Base64.encodeToString(
            mac.doFinal(bytes),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
        )
    }

    private fun randomNonce(): String {
        val bytes = ByteArray(18)
        SecureRandom().nextBytes(bytes)
        return Base64.encodeToString(
            bytes,
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
        )
    }

    private fun addEnrollmentHeader(
        conn: HttpURLConnection,
        token: String
    ) {
        if (token.isNotEmpty()) {
            conn.setRequestProperty("X-Koti-Enrollment", token)
        }
    }

    fun clearDeviceCredentialsForReenrollment(context: Context) {
        SecureCredentialStore.clearDeviceCredentials(context)

        context.getSharedPreferences("system_prefs", MODE_PRIVATE)
            .edit(commit = true) {
                remove("KotiKeyID")
                remove("KotiKeySecret")
            }
    }

    private fun addkotiSignatureHeaders(
        context: Context,
        conn: HttpURLConnection,
        path: String,
        body: ByteArray,
        existingHeaders: Map<String, String>
    ) {
        val prefs = context.getSharedPreferences("system_prefs", MODE_PRIVATE)
        val credentials = SecureCredentialStore.deviceCredentials(context)
        if (credentials != null) {
            SecureCredentialStore.finishLegacyCleanup(context)
        }
        val keyID = credentials?.keyID.orEmpty()
        val secret = credentials?.secret.orEmpty()

        if (keyID.isEmpty() || secret.isEmpty()) return

        val timestamp = (System.currentTimeMillis() / 1000L).toString()
        val nonce = randomNonce()
        val bodySha = sha256Hex(body)
        val canonicalPath = "/${path.removePrefix("/")}"

        val canonical = listOf(
            "POST",
            canonicalPath,
            timestamp,
            nonce,
            bodySha
        ).joinToString("\n")

        val signature = hmacSha256Base64Url(secret, canonical.toByteArray(Charsets.UTF_8))

        val deviceID = existingHeaders["X-Device-ID"]
            ?: prefs.getString("serverDeviceID", "")?.trim().orEmpty()

        if (deviceID.isNotEmpty()) {
            conn.setRequestProperty("X-Device-ID", deviceID)
        }

        conn.setRequestProperty("X-Koti-Key-ID", keyID)
        conn.setRequestProperty("X-Koti-Timestamp", timestamp)
        conn.setRequestProperty("X-Koti-Nonce", nonce)
        conn.setRequestProperty("X-Koti-Body-SHA256", bodySha)
        conn.setRequestProperty("X-Koti-Signature", signature)
    }
}
