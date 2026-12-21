"""Setup tests for this package."""

from plone import api
from plone.app.testing import setRoles
from plone.app.testing import TEST_USER_ID
from redturtle.volto.adapters.rss import CustomFeedItem
from redturtle.volto.interfaces import ICustomFeedItem

try:
    from plone.base.interfaces.syndication import IFeed
except ModuleNotFoundError:
    from Products.CMFPlone.interfaces.syndication import IFeed

from lxml import etree
from plone.app.testing import SITE_OWNER_NAME
from plone.app.testing import SITE_OWNER_PASSWORD
from plone.base.interfaces.syndication import IFeedSettings
from plone.namedfile.file import NamedBlobImage
from plone.testing.zope import Browser
from redturtle.volto.testing import REDTURTLE_VOLTO_API_FUNCTIONAL_TESTING

import os
import transaction
import unittest

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RSS_NS = "http://purl.org/rss/1.0/"
MEDIA_NS = "http://search.yahoo.com/mrss/"


class TestCustomRSSFeed(unittest.TestCase):
    layer = REDTURTLE_VOLTO_API_FUNCTIONAL_TESTING

    def setUp(self):
        self.app = self.layer["app"]
        self.portal = self.layer["portal"]
        old_behavior = self.portal["portal_types"]["News Item"].behaviors
        self.portal["portal_types"]["News Item"].behaviors = old_behavior + (
            "volto.preview_image",
        )
        self.portal_url = self.portal.absolute_url()
        self.feed = IFeed(self.portal)
        setRoles(self.portal, TEST_USER_ID, ["Manager"])

        filename = os.path.join(os.path.dirname(__file__), "logo.png")
        self.news1 = api.content.create(
            container=self.portal,
            type="News Item",
            title="News 1",
            description="",
        )
        self.news1.image = NamedBlobImage(
            data=open(filename, "rb").read(),
            filename="logo.png",
            contentType="image/png",
        )

        self.news2 = api.content.create(
            container=self.portal,
            type="News Item",
            title="News 2",
            description="",
        )
        self.news2.preview_image = NamedBlobImage(
            data=open(filename, "rb").read(),
            filename="logo.png",
            contentType="image/png",
        )

        self.news3 = api.content.create(
            container=self.portal,
            type="News Item",
            title="News 3",
            description="",
        )
        self.news3.image = NamedBlobImage(
            data=open(filename, "rb").read(),
            filename="image.png",
            contentType="image/png",
        )
        self.news3.preview_image = NamedBlobImage(
            data=open(filename, "rb").read(),
            filename="preview.png",
            contentType="image/png",
        )

    def test_assert_news_has_volto_preview_image(self):
        self.assertTrue(
            "volto.preview_image" in self.portal["portal_types"]["News Item"].behaviors
        )

    def test_rss_item_iface_provided(self):
        self.assertTrue(ICustomFeedItem.providedBy(self.news1))
        self.assertTrue(ICustomFeedItem.providedBy(self.news2))

    def test_rss_item_field_name_image(self):
        adapter_news_1 = CustomFeedItem(self.news1, self.feed)
        adapter_news_2 = CustomFeedItem(self.news2, self.feed)

        # news 1 has image field
        self.assertEqual(adapter_news_1.field_name, "image")

        # news 2 has the preview image field compiled, so has the default options
        # is to use image field field_name will be None
        self.assertEqual(adapter_news_2.field_name, None)

    def test_rss_item_field_name_preview_image(self):
        api.portal.set_registry_record(
            "redturtle.volto.rss_image_choice", "preview_image"
        )
        adapter_news_1 = CustomFeedItem(self.news1, self.feed)
        adapter_news_2 = CustomFeedItem(self.news2, self.feed)

        self.assertEqual(adapter_news_1.field_name, None)
        self.assertEqual(adapter_news_2.field_name, "preview_image")

    def test_rss_item_field_name_like_listing(self):
        api.portal.set_registry_record(
            "redturtle.volto.rss_image_choice", "listing_like"
        )
        adapter_news_1 = CustomFeedItem(self.news1, self.feed)
        adapter_news_2 = CustomFeedItem(self.news2, self.feed)
        adapter_news_3 = CustomFeedItem(self.news3, self.feed)

        self.assertEqual(adapter_news_1.field_name, "image")
        self.assertEqual(adapter_news_2.field_name, "preview_image")
        # image 3 has both image and preview_image, so the preview one is used
        self.assertEqual(adapter_news_3.field_name, "preview_image")


class TestRSSFeedValidity(unittest.TestCase):
    """The RSS view must render a well formed RSS 1.0 (RDF/XML) document.

    This guards against formatters (e.g. zpretty) that treat the RSS template as HTML
    and lowercase element names (rdf:RDF -> rdf:rdf).
    """

    layer = REDTURTLE_VOLTO_API_FUNCTIONAL_TESTING

    def setUp(self):
        self.app = self.layer["app"]
        self.portal = self.layer["portal"]
        setRoles(self.portal, TEST_USER_ID, ["Manager"])

        self.folder = api.content.create(
            container=self.portal, type="Folder", title="News folder"
        )
        filename = os.path.join(os.path.dirname(__file__), "logo.png")
        self.news = api.content.create(
            container=self.folder,
            type="News Item",
            title="News with image",
            description="",
        )
        with open(filename, "rb") as image:
            self.news.image = NamedBlobImage(
                data=image.read(),
                filename="logo.png",
                contentType="image/png",
            )
        self.news.reindexObject()
        api.content.transition(obj=self.news, transition="publish")

        IFeedSettings(self.folder).enabled = True
        transaction.commit()

        self.browser = Browser(self.app)
        self.browser.handleErrors = False
        self.browser.addHeader(
            "Authorization", f"Basic {SITE_OWNER_NAME}:{SITE_OWNER_PASSWORD}"
        )

    def get_feed(self):
        self.browser.open(f"{self.folder.absolute_url()}/RSS")
        return self.browser

    def get_feed_root(self):
        contents = self.get_feed().contents
        if isinstance(contents, str):
            contents = contents.encode("utf-8")
        # parse as XML, not HTML: element names are case sensitive
        return etree.fromstring(contents)

    def test_rss_content_type(self):
        browser = self.get_feed()
        self.assertTrue(
            browser.headers["Content-Type"].startswith("application/rdf+xml"),
            browser.headers["Content-Type"],
        )

    def test_rss_is_rdf_xml(self):
        root = self.get_feed_root()

        self.assertEqual(root.tag, f"{{{RDF_NS}}}RDF")
        self.assertIsNotNone(root.find(f"{{{RSS_NS}}}channel"))
        self.assertEqual(len(root.findall(f".//{{{RDF_NS}}}Seq")), 1)
        # no lowercased leftovers from an HTML formatter
        self.assertEqual(root.findall(f".//{{{RDF_NS}}}seq"), [])

    def test_rss_channel_image(self):
        root = self.get_feed_root()
        logo = f"{self.portal.absolute_url()}/logo.png"

        channel_image = root.find(f"{{{RSS_NS}}}channel/{{{RSS_NS}}}image")
        self.assertEqual(channel_image.get(f"{{{RDF_NS}}}resource"), logo)

        image = root.find(f"{{{RSS_NS}}}image")
        self.assertIsNotNone(image)
        self.assertEqual(image.get(f"{{{RDF_NS}}}about"), logo)
        self.assertEqual(image.findtext(f"{{{RSS_NS}}}url"), logo)
        self.assertTrue(image.findtext(f"{{{RSS_NS}}}title"))
        self.assertTrue(image.findtext(f"{{{RSS_NS}}}link"))

    def test_rss_item_image_is_media_content(self):
        root = self.get_feed_root()

        items = [
            item
            for item in root.findall(f"{{{RSS_NS}}}item")
            if item.findtext(f"{{{RSS_NS}}}title") == "News with image"
        ]
        self.assertEqual(len(items), 1)
        item = items[0]

        self.assertIsNone(item.find(f"{{{RSS_NS}}}enclosure"))
        media = item.findall(f"{{{MEDIA_NS}}}content")
        self.assertEqual(len(media), 1)
        self.assertEqual(media[0].get("medium"), "image")
        self.assertIn("/@@images/image/", media[0].get("url"))
        self.assertEqual(media[0].get("type"), "image/png")
        self.assertTrue(int(media[0].get("fileSize")) > 0)
