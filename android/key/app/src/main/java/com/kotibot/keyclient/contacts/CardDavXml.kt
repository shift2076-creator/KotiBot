package com.kotibot.keyclient.contacts

import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Element
import org.w3c.dom.Node

data class RemoteCard(val href: String, val etag: String, val data: String)

object CardDavXml {
    private const val DAV = "DAV:"
    private const val CARD = "urn:ietf:params:xml:ns:carddav"

    const val QUERY_ALL = """<?xml version="1.0" encoding="utf-8"?>
<C:addressbook-query xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:carddav">
<D:prop><D:getetag/><C:address-data/></D:prop>
<C:filter/>
</C:addressbook-query>"""

    private fun children(parent: Element, space: String, name: String): List<Element> {
        val found = mutableListOf<Element>()
        var node: Node? = parent.firstChild

        while (node != null) {
            if (node is Element && node.namespaceURI == space && node.localName == name) found += node
            node = node.nextSibling
        }

        return found
    }

    /** The cards a multistatus reply lists; entries without a 200 property set (deleted or missing) are skipped. */
    fun cards(xml: String): List<RemoteCard> {
        val factory = DocumentBuilderFactory.newInstance().apply {
            isNamespaceAware = true
            isExpandEntityReferences = false
            runCatching { setFeature("http://apache.org/xml/features/disallow-doctype-decl", true) }
        }
        val root = factory.newDocumentBuilder().parse(xml.byteInputStream()).documentElement
        val cards = mutableListOf<RemoteCard>()

        for (response in children(root, DAV, "response")) {
            val href = children(response, DAV, "href").firstOrNull()?.textContent?.trim() ?: continue

            for (propstat in children(response, DAV, "propstat")) {
                val status = children(propstat, DAV, "status").firstOrNull()?.textContent.orEmpty()

                if (" 200" !in status) continue

                val prop = children(propstat, DAV, "prop").firstOrNull() ?: continue
                val data = children(prop, CARD, "address-data").firstOrNull()?.textContent ?: continue
                val etag = children(prop, DAV, "getetag").firstOrNull()?.textContent?.trim().orEmpty()
                cards += RemoteCard(href, etag.trim('"'), data)
            }
        }

        return cards
    }
}
