"""What the tokens leave behind, one small file each beside the filestore, never in the database.

Created exclusively: two workers that receive the same token at once cannot both take it.
"""

import json
import os
import time
from pathlib import Path

from odoo.tools import config

from ..constants import AUTHORIZED_FOLDER, AUTHORIZED_KEPT_SECONDS, USED_FOLDER, USED_KEPT_SECONDS
from .token import ConnectRefused


class KeptFiles:
    kept_seconds = USED_KEPT_SECONDS
    suffix = ""

    def __init__(self, *subfolder):
        self.folder = Path(config["data_dir"]).joinpath(USED_FOLDER, *subfolder)

    def path(self, name):
        if not name.isalnum():
            raise ConnectRefused("the link names something the platform never makes")
        self.folder.mkdir(parents=True, exist_ok=True)
        self.forget_old()
        return self.folder / (name + self.suffix)

    def create(self, path, content=b""):
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)

    def forget_old(self):
        before = time.time() - self.kept_seconds
        for kept in self.folder.iterdir():
            if kept.is_file() and kept.stat().st_mtime < before:
                kept.unlink(missing_ok=True)


class UsedLinks(KeptFiles):
    def take(self, nonce):
        try:
            self.create(self.path(nonce))
        except FileExistsError as error:
            raise ConnectRefused("the link was used already") from error


class Authorizations(KeptFiles):
    """Who answered each authorization request, until the platform comes to read it once."""

    kept_seconds = AUTHORIZED_KEPT_SECONDS
    suffix = ".json"

    def __init__(self):
        super().__init__(AUTHORIZED_FOLDER)

    def give(self, request_id, user):
        answer = {"uid": user.id, "login": user.login, "name": user.name, "at": time.time()}
        try:
            self.create(self.path(request_id), json.dumps(answer).encode())
        except FileExistsError as error:
            raise ConnectRefused("the request was answered already") from error

    def take(self, request_id):
        path = self.path(request_id)
        try:
            answer = json.loads(path.read_text())
        except FileNotFoundError:
            return None
        path.unlink(missing_ok=True)
        return {"uid": answer["uid"], "login": answer["login"], "name": answer["name"]}
