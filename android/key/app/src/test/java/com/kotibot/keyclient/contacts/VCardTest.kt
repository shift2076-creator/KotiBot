package com.kotibot.keyclient.contacts

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VCardTest {
    private val card = "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:abc-1\r\nFN:Ada\\, Countess Lovelace\r\nN:Lovelace;Ada;;;\r\n" +
        "TEL;TYPE=CELL:+1 555 0100\r\nitem1.EMAIL:ada@example.org\r\nORG:Analytical;Engines\r\nNOTE:Line one\\nLine two\r\n" +
        "PHOTO;ENCODING=b:AAAA\r\n BBBB\r\nitem1.X-ABLabel:Home\r\nEND:VCARD\r\n"

    @Test fun parsesTheFieldsTheManagerEdits() {
        val contact = VCard.parse(card)
        assertEquals("abc-1", contact.uid)
        assertEquals("Ada, Countess Lovelace", contact.name)
        assertEquals(listOf("+1 555 0100"), contact.phones)
        assertEquals(listOf("ada@example.org"), contact.emails)
        assertEquals("Analytical, Engines", contact.organization)
        assertEquals("Line one\nLine two", contact.note)
    }

    @Test fun fallsBackToTheStructuredNameAndSortsNamelessLast() {
        val contact = VCard.parse("BEGIN:VCARD\nVERSION:3.0\nUID:x\nN:Babbage;Charles;;;\nEND:VCARD\n")
        assertEquals("Charles Babbage", contact.name)
        assertTrue(Contact(name = "").sortKey > Contact(name = "zed").sortKey)
    }

    @Test fun keepsWhatItDoesNotEditAndTheOriginalOrg() {
        val out = VCard.serialize(VCard.parse(card).copy(name = "Ada Lovelace"))
        assertTrue(out.contains("PHOTO;ENCODING=b:AAAABBBB"))
        assertTrue(out.contains("ORG:Analytical;Engines"))
        assertFalse(out.contains("X-ABLabel"))
        assertTrue(out.contains("N:Lovelace;Ada;;;"))
        assertTrue(out.startsWith("BEGIN:VCARD\r\nVERSION:3.0\r\nUID:abc-1\r\n"))
    }

    @Test fun rewritesAnEditedOrganizationAndRoundTrips() {
        val edited = VCard.parse(card).copy(organization = "Babbage & Co; Ltd", phones = listOf("1", "2"))
        val back = VCard.parse(VCard.serialize(edited))
        assertEquals("Babbage & Co; Ltd", back.organization.replace("\\", ""))
        assertEquals(listOf("1", "2"), back.phones)
        assertEquals(edited.uid, back.uid)
    }

    @Test fun foldsLongLinesAndUnfoldsThemAgain() {
        val note = "x".repeat(200)
        val out = VCard.serialize(Contact(uid = "u", name = "A", note = note))
        assertTrue(out.lines().all { it.length <= 76 })
        assertEquals(note, VCard.parse(out).note)
    }

    @Test fun escapesTextSoTheServerAcceptsOneCard() {
        val out = VCard.serialize(Contact(uid = "u", name = "A;B", note = "a\nb"))
        assertEquals(1, Regex("BEGIN:VCARD").findAll(out).count())
        assertTrue(out.contains("FN:A\\;B"))
        assertTrue(out.contains("NOTE:a\\nb"))
    }
}
