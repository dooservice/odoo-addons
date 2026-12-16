"""A person authorizes the AI as their own Odoo user, and the platform then queries as that user."""

import base64
import json
import time
import uuid
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import config

PLATFORM = Ed25519PrivateKey.generate()
PUBLIC = base64.b64encode(PLATFORM.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
TEXTS = {
    "title": "Authorize the AI",
    "body": "Read {database} as {user}?",
    "allow": "Allow",
    "cancel": "Cancel",
    "done": "Done, {user}.",
    "refused": "Only internal users can authorize.",
}


@tagged("post_install", "-at_install")
class TestQuery(HttpCase):
    def setUp(self):
        super().setUp()
        self.patcher = patch.dict(config.options, {"dooservice_connect_key": PUBLIC})
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.user = new_test_user(self.env, login="ana_ai", password="ana_ai", name="Ana <b>", groups="base.group_user,base.group_partner_manager")

    def token(self, **claims):
        body = {"exp": time.time() + 60, "nonce": uuid.uuid4().hex}
        body.update(claims)
        encoded = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
        return f"{encoded}.{base64.urlsafe_b64encode(PLATFORM.sign(encoded.encode())).decode().rstrip('=')}"

    def authorize_link(self, request_id):
        host = self.base_url().split("://", 1)[1]
        token = self.token(purpose="authorize", host=host, email="ana@acme.pe", request=request_id, texts=TEXTS)
        return f"/_dooservice/authorize?token={token}", token

    def query(self, **claims):
        response = self.url_open("/_dooservice/query", data=self.token(purpose="query", **claims))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_a_person_authorizes_and_the_platform_reads_it_once(self):
        request_id = uuid.uuid4().hex
        link, token = self.authorize_link(request_id)
        self.authenticate("ana_ai", "ana_ai")

        page = self.url_open(link)
        self.assertIn("Ana &lt;b&gt;", page.text)
        self.assertNotIn("Ana <b>", page.text)
        self.assertEqual(self.query(operation="authorization", request=request_id)["code"], "pending")

        csrf = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
        done = self.url_open("/_dooservice/authorize", data={"token": token, "csrf_token": csrf})
        self.assertIn("Done, Ana &lt;b&gt;.", done.text)

        answer = self.query(operation="authorization", request=request_id)
        self.assertEqual(answer["answer"]["uid"], self.user.id)
        self.assertEqual(self.query(operation="authorization", request=request_id)["code"], "pending")

    def test_a_query_runs_as_the_user_and_keeps_nothing(self):
        partner = self.env["res.partner"].create({"name": "Before"})
        self.env.flush_all()

        answer = self.query(
            operation="call",
            uid=self.user.id,
            model="res.partner",
            ids=[partner.id],
            method="write",
            args=[{"name": "After"}],
        )
        self.assertTrue(answer["ok"], answer)
        partner.invalidate_recordset()
        self.assertEqual(partner.name, "Before")

        answer = self.query(
            operation="search_read",
            uid=self.user.id,
            model="res.users",
            domain=[["id", "=", self.user.id]],
            fields=["login", "password"],
        )
        self.assertEqual(list(answer["answer"]["records"][0]), ["id", "login"])

    def test_secrets_and_strangers_are_refused(self):
        portal = new_test_user(self.env, login="paco_portal", groups="base.group_portal")
        cases = [
            (
                {"operation": "fields", "uid": self.env.ref("base.user_admin").id, "model": "ir.config_parameter"},
                "blocked",
            ),
            (
                {
                    "operation": "search_read",
                    "uid": self.user.id,
                    "model": "res.users",
                    "domain": [["password", "=", "x"]],
                },
                "blocked",
            ),
            ({"operation": "call", "uid": self.user.id, "model": "res.partner", "method": "sudo"}, "blocked"),
            ({"operation": "models", "uid": portal.id}, "not_authorized"),
            ({"operation": "models", "uid": self.user.id, "exp": time.time() - 120}, "refused"),
        ]
        for claims, code in cases:
            self.assertEqual(self.query(**claims)["code"], code, claims)
