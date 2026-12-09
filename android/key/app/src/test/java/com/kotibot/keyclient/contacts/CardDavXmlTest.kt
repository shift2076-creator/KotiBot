package com.kotibot.keyclient.contacts

import org.junit.Assert.assertEquals
import org.junit.Test

class CardDavXmlTest {
    @Test fun readsCardsAndSkipsMissingOnes() {
        val xml = """<?xml version="1.0"?>
<D:multistatus xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:carddav">
<D:response><D:href>/dav/books/contacts/a.vcf</D:href><D:propstat><D:prop>
<D:getetag>"e1"</D:getetag><C:address-data>BEGIN:VCARD
VERSION:3.0
UID:a
FN:Ada
END:VCARD
</C:address-data></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
<D:response><D:href>/dav/books/contacts/gone.vcf</D:href><D:status>HTTP/1.1 404 Not Found</D:status></D:response>
</D:multistatus>"""

        val cards = CardDavXml.cards(xml)
        assertEquals(1, cards.size)
        assertEquals("/dav/books/contacts/a.vcf", cards[0].href)
        assertEquals("e1", cards[0].etag)
        assertEquals("Ada", VCard.parse(cards[0].data).name)
    }
}
