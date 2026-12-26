"""Our caching policies must win over the plone.app.caching ones."""

from plone import api
from plone.app.testing import SITE_OWNER_NAME
from plone.app.testing import SITE_OWNER_PASSWORD
from plone.restapi.testing import RelativeSession
from Products.GenericSetup import EXTENSION
from Products.GenericSetup import profile_registry
from redturtle.volto.testing import REDTURTLE_VOLTO_API_FUNCTIONAL_TESTING
from redturtle.volto.testing import REDTURTLE_VOLTO_INTEGRATION_TESTING
from redturtle.volto.upgrades import to_4900

import os
import tempfile
import transaction
import unittest

TERSE = "plone.app.caching.terseCaching.plone.content.dynamic"
MAPPING = "plone.caching.interfaces.ICacheSettings.operationMapping"
PROXY_PROFILE = "profile-plone.app.caching:with-caching-proxy"
METADATA = """<?xml version="1.0"?>
<metadata>
  <version>1</version>
  <dependencies>
    <dependency>profile-redturtle.volto:default</dependency>
  </dependencies>
</metadata>
"""


class TestCachingProfile(unittest.TestCase):
    layer = REDTURTLE_VOLTO_INTEGRATION_TESTING

    def setUp(self):
        self.setup = api.portal.get_tool("portal_setup")
        self.registry = api.portal.get_tool("portal_registry")

    def assertOurPolicies(self):
        self.assertFalse(self.registry[f"{TERSE}.etags"])
        self.assertEqual(self.registry[f"{TERSE}.maxage"], 0)
        self.assertEqual(self.registry[f"{TERSE}.smaxage"], 60)
        self.assertEqual(self.registry[f"{TERSE}.vary"], "X-Anonymous, Accept")
        self.assertFalse(self.registry[f"{TERSE}.ramCache"])
        self.assertEqual(
            self.registry[
                "plone.app.caching.strongCaching.plone.stableResource.maxage"
            ],
            86400,
        )
        for ruleset in ("plone.content.itemView", "plone.content.folderView"):
            self.assertEqual(
                self.registry[MAPPING][ruleset], "plone.app.caching.noCaching"
            )

    def test_policies_after_install(self):
        self.assertOurPolicies()
        # the rest of with-caching-proxy profile is applied too
        self.assertTrue(
            self.registry[
                "plone.app.caching.moderateCaching.plone.content.file.lastModified"
            ]
        )

    def test_policies_are_kept_when_a_dependent_addon_is_installed(self):
        with tempfile.TemporaryDirectory() as path:
            with open(os.path.join(path, "metadata.xml"), "w") as metadata:
                metadata.write(METADATA)
            profile_registry.registerProfile(
                "test-dependent-addon", "", "", path, "redturtle.volto", EXTENSION
            )
            self.addCleanup(
                profile_registry.unregisterProfile,
                "test-dependent-addon",
                "redturtle.volto",
            )
            self.setup.runAllImportStepsFromProfile(
                "profile-redturtle.volto:test-dependent-addon"
            )
        self.assertOurPolicies()

    def test_upgrade_restores_overwritten_policies(self):
        self.setup.runAllImportStepsFromProfile(PROXY_PROFILE)
        self.assertEqual(self.registry[f"{TERSE}.maxage"], 10)

        to_4900(self.setup)

        self.assertOurPolicies()

    def test_upgrade_keeps_custom_values(self):
        self.setup.runAllImportStepsFromProfile(PROXY_PROFILE)
        self.registry[f"{TERSE}.maxage"] = 5
        self.registry[MAPPING] = {
            **self.registry[MAPPING],
            "plone.content.itemView": "plone.app.caching.moderateCaching",
        }

        to_4900(self.setup)

        self.assertEqual(self.registry[f"{TERSE}.maxage"], 5)
        self.assertEqual(
            self.registry[MAPPING]["plone.content.itemView"],
            "plone.app.caching.moderateCaching",
        )
        self.assertFalse(self.registry[f"{TERSE}.etags"])


class TestCachingRegistryEndpoints(unittest.TestCase):
    """Endpoints that read from the registry share plone.content.dynamic ruleset:
    with etags, a change that doesn't touch the catalog would answer 304.
    """

    layer = REDTURTLE_VOLTO_API_FUNCTIONAL_TESTING

    def setUp(self):
        self.session = RelativeSession(self.layer["portal"].absolute_url())
        self.session.headers.update({"Accept": "application/json"})
        self.session.auth = (SITE_OWNER_NAME, SITE_OWNER_PASSWORD)
        self.addCleanup(self.session.close)

    def test_logged_user_sees_registry_changes(self):
        first = self.session.get("/@site")
        self.assertEqual(
            first.headers["X-Cache-Rule"],
            "plone.content.dynamic",
        )

        api.portal.set_registry_record("plone.robots_txt", "Changed")
        transaction.commit()

        # what a browser does with the response it has in cache
        headers = {}
        if first.headers.get("ETag"):
            headers["If-None-Match"] = first.headers["ETag"]
        second = self.session.get("/@site", headers=headers)

        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["plone.robots_txt"], "Changed")
