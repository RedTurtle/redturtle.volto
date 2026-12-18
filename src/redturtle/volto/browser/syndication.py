from Products.CMFPlone.browser.syndication.views import FeedView


class RSSFeedView(FeedView):
    """RSS 1.0 (RDF) feed.

    Products.CMFPlone's FeedView answers with ``application/atom+xml`` for
    every feed type: RSS 1.0 is RDF/XML, so use the right Content-Type.
    """

    content_type = "application/rdf+xml"
