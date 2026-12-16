import logging

from odoo import http
from odoo.http import request

from ..constants import LANDING, PURPOSE_AUTHORIZE, SIGN_IN
from ..services.authorizing import AuthorizePage
from ..services.query import Query
from ..services.signing_in import SigningIn
from ..services.token import ConnectNotReady, ConnectRefused, ConnectToken
from ..services.used import Authorizations, UsedLinks

_logger = logging.getLogger(__name__)


class ConnectController(http.Controller):
    @http.route("/_dooservice/connect", type="http", auth="none", methods=["GET"], csrf=False)
    def connect(self, token=None):
        """From «Open instance» in the panel: signed in as the administrator, or at Odoo's login when that cannot be."""
        try:
            claims = ConnectToken.claims(token, request.httprequest.host)
            UsedLinks().take(str(claims["nonce"]))
            signing_in = SigningIn(request.env)
            admin = signing_in.administrator()
            signing_in.open(admin)
            _logger.info("Dooservice Connect: %s signed in as %s", claims["email"], admin.login)
        except ConnectNotReady:
            _logger.warning("Dooservice Connect has no platform key yet; Odoo reads it when it restarts")
            return request.redirect(SIGN_IN)
        except ConnectRefused as refused:
            _logger.warning("Dooservice Connect refused a link: %s", refused)
            return request.redirect(SIGN_IN)
        return request.redirect(LANDING)

    @http.route("/_dooservice/authorize", type="http", auth="user", methods=["GET", "POST"])
    def authorize(self, token=None, **_params):
        """The person, signed in to Odoo as themselves, lets the platform's AI read as that user."""
        try:
            claims = ConnectToken.claims(token, request.httprequest.host, PURPOSE_AUTHORIZE)
        except ConnectRefused as refused:
            _logger.warning("Dooservice Connect refused an authorization link: %s", refused)
            return request.redirect(LANDING)
        user = request.env.user
        page = AuthorizePage(claims.get("texts"), user)
        if not page.allowed(user):
            return page.refused()
        if request.httprequest.method != "POST":
            return page.asking(token)
        try:
            UsedLinks().take(str(claims["nonce"]))
            Authorizations().give(str(claims["request"]), user)
        except ConnectRefused as refused:
            _logger.warning("Dooservice Connect refused an authorization: %s", refused)
            return page.refused()
        _logger.info("Dooservice Connect: %s authorized the AI as %s", claims["email"], user.login)
        return page.done()

    @http.route("/_dooservice/query", type="http", auth="none", methods=["POST"], csrf=False, readonly=False)
    def query(self):
        """One query from the platform, the token as the whole body: always 200, the outcome in the JSON."""
        answer = Query(request.env).answer(request.httprequest.get_data(as_text=True).strip())
        return request.make_response(answer, headers=[("Content-Type", "application/json")])
