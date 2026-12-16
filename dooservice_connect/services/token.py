"""A token from the platform: what it says, and whether the platform signed it, for this purpose,
this database, now.

`<claims>.<signature>`, both base64url: the claims are JSON with the `purpose`, the host and the
environment the token was made for, a one-time `nonce` and `exp`, and what its purpose needs.
Only the platform holds the private key; this Odoo has the public one in odoo.conf, so nobody
who reads the database, the file or a backup can make a token.
"""

import base64
import json
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from odoo.tools import config

from ..constants import CONFIG_ENVIRONMENT, CONFIG_KEY, LEEWAY_SECONDS, PURPOSE_CONNECT, REQUIRED_CLAIMS


class ConnectRefused(Exception):
    """Why a link does not sign anybody in; said to nobody but the log."""


class ConnectNotReady(ConnectRefused):
    """This Odoo has no platform key yet: it reads odoo.conf when it starts."""


class ConnectToken:
    @staticmethod
    def decoded(part):
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

    @classmethod
    def claims(cls, token, host=None, purpose=PURPOSE_CONNECT):
        """The claims of a token signed for `purpose`; `host` is left unchecked when None."""
        key = config.get(CONFIG_KEY) or ""
        if not key:
            raise ConnectNotReady("this Odoo has no platform key")
        claims_part, _, signature_part = (token or "").partition(".")
        if not claims_part or not signature_part:
            raise ConnectRefused("not a link from the platform")
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(
                cls.decoded(signature_part), claims_part.encode()
            )
            claims = json.loads(cls.decoded(claims_part))
        except (InvalidSignature, ValueError) as error:
            raise ConnectRefused("the signature does not hold") from error
        if (claims.get("purpose") or PURPOSE_CONNECT) != purpose:
            raise ConnectRefused("the link is for something else")
        if host is not None and str(claims.get("host") or "").lower() != host.lower():
            raise ConnectRefused("the link is for another address")
        environment = config.get(CONFIG_ENVIRONMENT) or ""
        if environment and str(claims.get("environment") or "") != environment:
            raise ConnectRefused("the link is for another environment")
        if float(claims.get("exp") or 0) + LEEWAY_SECONDS < time.time():
            raise ConnectRefused("the link expired")
        if not all(claims.get(name) for name in REQUIRED_CLAIMS[purpose]):
            raise ConnectRefused("the link names nobody")
        return claims
