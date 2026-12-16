"""How a token from the platform is checked, where what it leaves behind is kept, and what a
query may never read."""

#: The option of odoo.conf with the platform's public key, written there by the agent.
CONFIG_KEY = "dooservice_connect_key"
#: The option with this Odoo's environment: every Odoo trusts the same key, so a link names one.
CONFIG_ENVIRONMENT = "dooservice_environment_id"
#: How late a link may arrive past its expiry, for a server's clock a little behind.
LEEWAY_SECONDS = 30
#: Under the data dir, outside the database: a backup taken elsewhere carries none of it.
USED_FOLDER = "dooservice_connect"
#: A used link is remembered for longer than it could ever be valid.
USED_KEPT_SECONDS = 15 * 60
#: Where a signed-in person lands.
LANDING = "/odoo"
#: Where a link that cannot sign anybody in sends them: Odoo's own login, never a dead end.
#: Why it did not is only in the log.
SIGN_IN = "/web/login"

#: A token without a purpose is a sign-in link from «Open instance».
PURPOSE_CONNECT = "connect"
#: A person lets the platform's AI read Odoo as their own user.
PURPOSE_AUTHORIZE = "authorize"
#: The platform runs one query as a user who authorized it.
PURPOSE_QUERY = "query"
#: The claims a token of each purpose cannot go without.
REQUIRED_CLAIMS = {
    PURPOSE_CONNECT: ("email", "nonce"),
    PURPOSE_AUTHORIZE: ("email", "nonce", "request"),
    PURPOSE_QUERY: ("nonce", "operation"),
}

#: Beside the used links: one file per answered authorization, until the platform reads it.
AUTHORIZED_FOLDER = "authorized"
#: An authorization the platform never came to read is forgotten after a day.
AUTHORIZED_KEPT_SECONDS = 24 * 60 * 60

#: The operations a query token may name.
OPERATION_AUTHORIZATION = "authorization"
OPERATION_MODELS = "models"
OPERATION_FIELDS = "fields"
OPERATION_SEARCH_READ = "search_read"
OPERATION_CALL = "call"

#: The codes a failed query answers with.
CODE_REFUSED = "refused"
CODE_PENDING = "pending"
CODE_NOT_AUTHORIZED = "not_authorized"
CODE_BLOCKED = "blocked"
CODE_FAILED = "failed"

#: The most records one query reads.
MAX_ROWS = 500
#: The largest answer a query sends back.
MAX_ANSWER_BYTES = 5_000_000
#: The longest reason a failed query carries.
MAX_REASON = 500
#: What a model's fields are described with.
FIELD_ATTRIBUTES = ["string", "type", "relation", "required", "readonly", "store", "selection", "help"]

#: Models that hold secrets: never queried, whoever the user is.
BLOCKED_MODELS = frozenset(
    {
        "ir.config_parameter",
        "res.users.apikeys",
        "res.users.apikeys.description",
        "auth_totp.device",
        "ir.mail_server",
        "fetchmail.server",
    }
)
#: A field whose name holds any of these is never shown, read, searched or sorted on.
SECRET_WORDS = ("password", "passwd", "secret", "token", "api_key", "apikey", "private_key", "hmac", "totp")
#: Methods that would leave the user's own rights behind.
BLOCKED_METHODS = frozenset({"sudo", "with_user", "with_env", "with_company"})

#: The QWeb page where a person authorizes the AI, inside Odoo's own login layout; read from the
#: module's folder when asked, since the module is never installed.
AUTHORIZE_TEMPLATE = "views/authorize.xml"
#: What that page shows: the question, its answer, or why this user cannot answer it.
PAGE_ASKING = "asking"
PAGE_DONE = "done"
PAGE_REFUSED = "refused"
#: The words the token brings for that page.
PAGE_TEXTS = ("title", "body", "allow", "cancel", "done", "refused")
