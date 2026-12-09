package com.kotibot.keyclient.contacts

import java.util.UUID

/** A contact as the manager edits it. Fields it does not edit stay in [extra] and are written back untouched. */
data class Contact(
    val uid: String = UUID.randomUUID().toString(),
    val name: String = "",
    val phones: List<String> = emptyList(),
    val emails: List<String> = emptyList(),
    val organization: String = "",
    val note: String = "",
    val version: String = "3.0",
    val extra: List<String> = emptyList(),
    val orgLine: String? = null
) {
    val sortKey: String get() = name.lowercase().ifEmpty { "￿" }
    val title: String get() = name.ifBlank { phones.firstOrNull() ?: emails.firstOrNull() ?: "No name" }
}

object VCard {
    private val MANAGED = setOf("BEGIN", "END", "VERSION", "FN", "N", "TEL", "EMAIL", "ORG", "NOTE", "UID", "X-ABLABEL")

    fun unfold(text: String): List<String> {
        val lines = mutableListOf<String>()

        for (line in text.replace("\r\n", "\n").replace('\r', '\n').split('\n')) {
            if ((line.startsWith(" ") || line.startsWith("\t")) && lines.isNotEmpty()) {
                lines[lines.lastIndex] = lines.last() + line.substring(1)
            } else if (line.isNotEmpty()) {
                lines += line
            }
        }

        return lines
    }

    private fun split(line: String): Triple<String, String, String>? {
        var quoted = false

        for ((index, character) in line.withIndex()) {
            if (character == '"') quoted = !quoted
            if (character == ':' && !quoted) {
                val head = line.substring(0, index)
                val name = head.substringBefore(';').substringAfterLast('.').uppercase()
                return Triple(name, head.substringAfter(';', ""), line.substring(index + 1))
            }
        }

        return null
    }

    fun unescape(value: String): String {
        val out = StringBuilder()
        var index = 0

        while (index < value.length) {
            val character = value[index]

            if (character == '\\' && index + 1 < value.length) {
                index++
                out.append(if (value[index] == 'n' || value[index] == 'N') '\n' else value[index])
            } else {
                out.append(character)
            }

            index++
        }

        return out.toString()
    }

    fun escape(value: String): String = value
        .replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")

    /** Splits on separators that are not escaped. */
    private fun components(value: String, separator: Char): List<String> {
        val parts = mutableListOf<String>()
        val current = StringBuilder()
        var index = 0

        while (index < value.length) {
            val character = value[index]

            if (character == '\\' && index + 1 < value.length) {
                current.append(character).append(value[index + 1])
                index++
            } else if (character == separator) {
                parts += current.toString()
                current.clear()
            } else {
                current.append(character)
            }

            index++
        }

        parts += current.toString()
        return parts
    }

    private fun organization(line: String?): String {
        val value = line?.let { split(it)?.third } ?: return ""
        return components(value, ';').map { unescape(it) }.filter { it.isNotBlank() }.joinToString(", ")
    }

    fun parse(text: String): Contact {
        var uid = ""
        var name = ""
        var structured = ""
        var version = "3.0"
        var note = ""
        var orgLine: String? = null
        val phones = mutableListOf<String>()
        val emails = mutableListOf<String>()
        val extra = mutableListOf<String>()

        for (line in unfold(text)) {
            val (property, _, value) = split(line) ?: continue

            when (property) {
                "UID" -> uid = value.trim()
                "VERSION" -> version = value.trim().ifEmpty { "3.0" }
                "FN" -> name = unescape(value).trim()
                "N" -> structured = components(value, ';').map { unescape(it) }
                    .let { listOf(it.getOrElse(1) { "" }, it.getOrElse(0) { "" }) }
                    .filter { it.isNotBlank() }.joinToString(" ")
                "TEL" -> value.trim().takeIf { it.isNotEmpty() }?.let { phones += it.removePrefix("tel:") }
                "EMAIL" -> value.trim().takeIf { it.isNotEmpty() }?.let { emails += it }
                "ORG" -> orgLine = line
                "NOTE" -> note = unescape(value)
                "BEGIN", "END", "X-ABLABEL" -> Unit
                else -> if (property !in MANAGED) extra += line
            }
        }

        return Contact(
            uid = uid.ifEmpty { UUID.randomUUID().toString() },
            name = name.ifEmpty { structured },
            phones = phones, emails = emails,
            organization = organization(orgLine), note = note,
            version = version, extra = extra, orgLine = orgLine
        )
    }

    private fun fold(line: String): String {
        if (line.length <= 75) return line

        val out = StringBuilder(line.substring(0, 75))
        var index = 75

        while (index < line.length) {
            val end = minOf(index + 74, line.length)
            out.append("\r\n ").append(line, index, end)
            index = end
        }

        return out.toString()
    }

    fun serialize(contact: Contact): String {
        val lines = mutableListOf("BEGIN:VCARD", "VERSION:${contact.version}", "UID:${contact.uid}")
        val name = contact.name.trim()
        val last = name.substringAfterLast(' ', "")
        val first = if (last.isEmpty()) name else name.substringBeforeLast(' ')

        lines += "FN:${escape(name)}"
        lines += "N:${escape(last)};${escape(first)};;;"

        contact.phones.map { it.trim() }.filter { it.isNotEmpty() }
            .forEach { lines += "TEL;TYPE=CELL:${it.replace("\n", " ")}" }
        contact.emails.map { it.trim() }.filter { it.isNotEmpty() }
            .forEach { lines += "EMAIL:${it.replace("\n", " ")}" }

        if (contact.orgLine != null && organization(contact.orgLine) == contact.organization) {
            lines += contact.orgLine
        } else if (contact.organization.isNotBlank()) {
            lines += "ORG:${escape(contact.organization.trim())}"
        }

        if (contact.note.isNotBlank()) lines += "NOTE:${escape(contact.note.trim())}"

        lines += contact.extra
        lines += "END:VCARD"
        return lines.joinToString("\r\n") { fold(it) } + "\r\n"
    }
}
