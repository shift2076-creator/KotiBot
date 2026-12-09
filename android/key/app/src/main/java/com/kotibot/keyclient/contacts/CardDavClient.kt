package com.kotibot.keyclient.contacts

import java.net.URI
import java.util.concurrent.TimeUnit
import okhttp3.Credentials
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

class CardDavException(val code: Int, message: String) : Exception(message)

/** Talks to the contacts book on the KotiBot server; see subsystems/contacts/carddav.py there. */
class CardDavClient(
    host: String,
    private val email: String,
    private val password: String,
    private val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .followRedirects(false)
        .build()
) {
    private val book = "https://${host.trim()}/dav/books/contacts/"

    private fun request(url: String, method: String, body: String? = null, type: String = "application/xml"): Request.Builder =
        Request.Builder().url(url).header("Authorization", Credentials.basic(email.trim(), password, Charsets.UTF_8))
            .method(method, body?.toRequestBody("$type; charset=utf-8".toMediaType()))

    private fun fail(code: Int): Nothing = throw CardDavException(code, when (code) {
        401 -> "Wrong email or device password"
        404 -> "Contacts are only reachable on the home network"
        412 -> "This contact changed somewhere else. Refresh and try again"
        429 -> "Too many attempts. Wait a minute and try again"
        507 -> "The contact book is full"
        else -> "The server answered $code"
    })

    private fun target(href: String): String = URI(book).resolve(href).toString()

    fun list(): List<Pair<RemoteCard, Contact>> {
        http.newCall(request(book, "REPORT", CardDavXml.QUERY_ALL).header("Depth", "1").build()).execute().use { reply ->
            if (reply.code != 207) fail(reply.code)

            return CardDavXml.cards(reply.body?.string().orEmpty())
                .map { it to VCard.parse(it.data) }
                .sortedBy { it.second.sortKey }
        }
    }

    /** Creates or replaces a card. Returns the new ETag, empty when the server sent none. */
    fun save(contact: Contact, href: String?, etag: String?): Pair<String, String> {
        val path = href ?: "${book}${contact.uid}.vcf"
        val builder = request(target(path), "PUT", VCard.serialize(contact), "text/vcard")

        if (href == null) builder.header("If-None-Match", "*") else if (!etag.isNullOrEmpty()) builder.header("If-Match", "\"$etag\"")

        http.newCall(builder.build()).execute().use { reply ->
            if (reply.code != 201 && reply.code != 204) fail(reply.code)
            return path to reply.header("ETag").orEmpty().trim('"')
        }
    }

    fun delete(href: String, etag: String?) {
        val builder = request(target(href), "DELETE")

        if (!etag.isNullOrEmpty()) builder.header("If-Match", "\"$etag\"")

        http.newCall(builder.build()).execute().use { reply ->
            if (reply.code != 204 && reply.code != 404) fail(reply.code)
        }
    }

    /** Throws when the host, email or password is wrong. */
    fun check() {
        http.newCall(request(book, "PROPFIND", "<D:propfind xmlns:D=\"DAV:\"><D:prop><D:resourcetype/></D:prop></D:propfind>")
            .header("Depth", "0").build()).execute().use { reply ->
            if (reply.code != 207) fail(reply.code)
        }
    }
}
