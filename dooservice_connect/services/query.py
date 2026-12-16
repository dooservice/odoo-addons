"""One query the platform runs as a user who authorized it, with that user's groups and record
rules, instead of `odoo shell` as the administrator.

Nothing is kept unless the token asks to commit, and no secret is answered, whoever the user is.
"""

import json
import logging

from ..constants import (
    BLOCKED_METHODS,
    BLOCKED_MODELS,
    CODE_BLOCKED,
    CODE_FAILED,
    CODE_NOT_AUTHORIZED,
    CODE_PENDING,
    CODE_REFUSED,
    FIELD_ATTRIBUTES,
    MAX_ANSWER_BYTES,
    MAX_REASON,
    MAX_ROWS,
    OPERATION_AUTHORIZATION,
    OPERATION_CALL,
    OPERATION_FIELDS,
    OPERATION_MODELS,
    OPERATION_SEARCH_READ,
    PURPOSE_QUERY,
    SECRET_WORDS,
)
from .token import ConnectRefused, ConnectToken
from .used import Authorizations, UsedLinks

_logger = logging.getLogger(__name__)


class QueryFailed(Exception):
    def __init__(self, code, error):
        super().__init__(error)
        self.code = code


class Secrets:
    @staticmethod
    def named(name):
        lowered = str(name).lower()
        return any(word in lowered for word in SECRET_WORDS)

    @classmethod
    def mentioned(cls, value):
        """Whether any text inside `value`, however deep, names a secret."""
        if isinstance(value, str):
            return cls.named(value)
        if isinstance(value, dict):
            return any(cls.mentioned(key) or cls.mentioned(item) for key, item in value.items())
        if isinstance(value, (list, tuple)):
            return any(cls.mentioned(item) for item in value)
        return False

    @classmethod
    def in_domain(cls, domain):
        for term in domain or []:
            if isinstance(term, (list, tuple)) and len(term) == 3 and isinstance(term[0], str):
                if cls.named(term[0]) or (isinstance(term[2], (list, tuple)) and cls.in_domain(term[2])):
                    return True
            elif isinstance(term, (list, tuple)) and cls.in_domain(term):
                return True
        return False

    @classmethod
    def removed(cls, value):
        """`value` without the keys, however deep, that name a secret."""
        if isinstance(value, dict):
            return {key: cls.removed(item) for key, item in value.items() if not cls.named(key)}
        if isinstance(value, (list, tuple)):
            return [cls.removed(item) for item in value]
        return value

    @classmethod
    def kept_out(cls, names):
        return [name for name in names or [] if not cls.named(name)]


class Query:
    def __init__(self, env):
        self.env = env
        self.claims = {}

    def answer(self, token):
        try:
            self.claims = ConnectToken.claims(token, purpose=PURPOSE_QUERY)
            UsedLinks().take(str(self.claims["nonce"]))
        except ConnectRefused as refused:
            _logger.warning("Dooservice Connect refused a query: %s", refused)
            return self.failure(CODE_REFUSED, str(refused))
        try:
            body = json.dumps({"ok": True, "answer": self.run()}, default=str)
            if len(body) > MAX_ANSWER_BYTES:
                raise QueryFailed(CODE_FAILED, "the answer is too large; ask for fewer records or fields")
        except QueryFailed as failed:
            self.env.cr.rollback()
            return self.failure(failed.code, str(failed))
        except Exception as failure:
            self.env.cr.rollback()
            return self.failure(CODE_FAILED, f"{type(failure).__name__}: {failure}")
        if not self.claims.get("commit"):
            self.env.cr.rollback()
        return body

    @staticmethod
    def failure(code, error):
        return json.dumps({"ok": False, "code": code, "error": error[:MAX_REASON]})

    def run(self):
        operations = {
            OPERATION_AUTHORIZATION: self.authorization,
            OPERATION_MODELS: self.models,
            OPERATION_FIELDS: self.fields,
            OPERATION_SEARCH_READ: self.search_read,
            OPERATION_CALL: self.call,
        }
        operation = operations.get(self.claims["operation"])
        if not operation:
            raise QueryFailed(CODE_FAILED, f"unknown operation {self.claims['operation']}")
        return operation()

    def authorization(self):
        answer = Authorizations().take(str(self.claims.get("request") or ""))
        if not answer:
            raise QueryFailed(CODE_PENDING, "nobody has authorized it yet")
        return answer

    def as_user(self):
        user = self.env["res.users"].sudo().browse(int(self.claims.get("uid") or 0)).exists()
        if not user or not user.active or user.share:
            raise QueryFailed(CODE_NOT_AUTHORIZED, "the user is not an active internal user of this Odoo")
        return self.env(user=user.id, su=False)

    def model(self):
        env = self.as_user()
        name = self.claims.get("model")
        if name in BLOCKED_MODELS:
            raise QueryFailed(CODE_BLOCKED, f"{name} holds secrets")
        return env[name]

    def limit(self):
        return min(int(self.claims.get("limit") or MAX_ROWS), MAX_ROWS)

    def offset(self):
        return int(self.claims.get("offset") or 0)

    def models(self):
        domain = [("transient", "=", False), ("model", "not in", list(BLOCKED_MODELS))]
        search = self.claims.get("search")
        if search:
            domain += ["|", ("model", "ilike", search), ("name", "ilike", search)]
        models = self.as_user()["ir.model"]
        return {
            "count": models.search_count(domain),
            "models": models.search_read(
                domain, ["model", "name"], limit=self.limit(), offset=self.offset(), order="model"
            ),
        }

    def fields(self):
        described = self.model().fields_get(attributes=FIELD_ATTRIBUTES)
        names = Secrets.kept_out(self.claims.get("fields") or list(described))
        return {"fields": {name: described[name] for name in names if name in described}}

    def search_read(self):
        model = self.model()
        domain = self.claims.get("domain") or []
        order = self.claims.get("order") or None
        if Secrets.in_domain(domain) or (order and Secrets.named(order)):
            raise QueryFailed(CODE_BLOCKED, "secrets cannot be searched or sorted on")
        records = model.search(domain, limit=self.limit(), offset=self.offset(), order=order)
        return {
            "count": model.search_count(domain),
            "records": records.read(Secrets.kept_out(self.claims.get("fields")) or ["display_name"]),
        }

    def call(self):
        target = self.model()
        method = str(self.claims.get("method") or "")
        args = self.claims.get("args") or []
        kwargs = self.claims.get("kwargs") or {}
        if not method or method.startswith("_") or method in BLOCKED_METHODS:
            raise QueryFailed(CODE_BLOCKED, f"{method} cannot be called")
        if Secrets.mentioned(args) or Secrets.mentioned(kwargs):
            raise QueryFailed(CODE_BLOCKED, "secrets cannot be named in a call")
        if self.claims.get("ids"):
            target = target.browse(self.claims["ids"])
        result = getattr(target, method)(*args, **kwargs)
        if hasattr(result, "_name") and hasattr(result, "ids"):
            result = {"model": result._name, "ids": result.ids}
        return {"result": Secrets.removed(result)}
