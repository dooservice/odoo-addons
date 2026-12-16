"""The page where a person lets the platform's AI read Odoo as their own user.

Its words come in the token, already in the person's language; `{user}` and `{database}` in them
become this user's name and this database's.
"""

from pathlib import Path

from lxml import etree

from odoo.http import request
from odoo.tools import config

from ..constants import AUTHORIZE_TEMPLATE, LANDING, PAGE_ASKING, PAGE_DONE, PAGE_REFUSED, PAGE_TEXTS


class AuthorizePage:
    def __init__(self, texts, user):
        given = texts if isinstance(texts, dict) else {}
        self.texts = {key: self.filled(str(given.get(key) or ""), user) for key in PAGE_TEXTS}

    @staticmethod
    def filled(text, user):
        return text.replace("{user}", user.name or "").replace("{database}", request.db or "")

    @staticmethod
    def allowed(user):
        return bool(user) and user.active and not user.share

    def render(self, state, token=None):
        template = etree.parse(str(Path(__file__).parent.parent / AUTHORIZE_TEMPLATE)).getroot()
        values = {
            "state": state,
            "texts": self.texts,
            "title": self.texts["title"],
            "token": token,
            "landing": LANDING,
            "db": request.db,
            "disable_database_manager": not config["list_db"],
        }
        return request.make_response(request.env["ir.qweb"]._render(template, values))

    def asking(self, token):
        return self.render(PAGE_ASKING, token)

    def done(self):
        return self.render(PAGE_DONE)

    def refused(self):
        return self.render(PAGE_REFUSED)
