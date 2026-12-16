# Dooservice Connect for Odoo, 16.0 to 20.0

`dooservice_connect` signs a person in from **Open instance** in the panel as this Odoo's
administrator, as Connect does on Odoo.sh: the panel's account is never the person's Odoo
user. The panel decides who may (a developer of the environment; on production, only a
project admin) and signs a link for the address it opens, valid once and for a minute; this
Odoo checks it with the platform's public key, logs who came in, and sends anything it
cannot accept to its own login page.

It is a server-wide module, loaded from `odoo.conf` and never installed: a database taken
elsewhere carries nothing of it, and the links already used are remembered beside the
filestore, not in the database. The platform writes:

```ini
[options]
server_wide_modules = base,web,dooservice_connect
dooservice_connect_key = <the platform's public key, base64>
```

## The AI reading as the person

The same key signs two more kinds of token, each accepted only on its own route:

- `/_dooservice/authorize`: the person signs in to Odoo as themselves and, on a page in
  Odoo's login layout, lets the platform's AI read as that user. Only internal users can.
  The answer waits beside the filestore until the platform reads it, once.
- `/_dooservice/query`: the platform runs one query (`models`, `fields`, `search_read` or
  `call`) as that user, with their groups and record rules, and gets JSON back. Nothing is
  kept unless the token asks to commit, and secrets are never answered: the models that
  hold them, and fields named like passwords, tokens or keys.

No users, API keys or tables are created.

## Branches

One branch per Odoo version: `16.0`, `17.0`, `18.0`, `19.0`, `20.0`. The module is the
same in all of them; what differs is what each version of Odoo names differently.

## Tests

```sh
odoo -d test -i dooservice_connect --test-tags /dooservice_connect --stop-after-init
```

## License

LGPL-3.0, like Odoo's own modules.

"Dooservice" and its logo are trademarks and are not covered by the license: see
[TRADEMARK.md](TRADEMARK.md). Contributions require the [Contributor License Agreement](CLA.md).
