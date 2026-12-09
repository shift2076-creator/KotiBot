package com.kotibot.keyclient.contacts

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Where the contacts live and how to sign in. The device password is kept encrypted with a key that never leaves the phone. */
class ContactsSettings(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("contacts_prefs", Context.MODE_PRIVATE)

    var host: String
        get() = prefs.getString("host", "kotibot.lan").orEmpty().ifBlank { "kotibot.lan" }
        set(value) = prefs.edit { putString("host", value.trim()) }

    var email: String
        get() = prefs.getString("email", "").orEmpty()
        set(value) = prefs.edit { putString("email", value.trim()) }

    var password: String
        get() = decrypt(prefs.getString("password", "").orEmpty())
        set(value) = prefs.edit { putString("password", encrypt(value)) }

    val isSignedIn: Boolean get() = email.isNotBlank() && password.isNotEmpty()

    fun signOut() = prefs.edit { remove("password") }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }

        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(
                KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setKeySize(256)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build()
            )
        }.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val sealed = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(cipher.iv + sealed, Base64.NO_WRAP)
    }

    private fun decrypt(stored: String): String {
        if (stored.isEmpty()) return ""

        return try {
            val bytes = Base64.decode(stored, Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes, 0, 12))
            String(cipher.doFinal(bytes, 12, bytes.size - 12), Charsets.UTF_8)
        } catch (_: Exception) {
            ""
        }
    }

    private companion object {
        const val ALIAS = "kotibot_contacts_password"
    }
}
