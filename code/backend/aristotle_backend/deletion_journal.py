"""Durable deletion intents on a separate volume, retained across database restores."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select

from .config import deployment_mode
from .db import Material
from .flow_support import erase_material

STORE = "INSERT OR IGNORE INTO deleted_materials (material_id) VALUES (?)"


class JournalUnavailable(RuntimeError):
    """The service cannot guarantee that a deletion will survive a restore."""


def journal_path():
    mode = deployment_mode()
    value = os.getenv("ARISTOTLE_DELETION_JOURNAL")
    if value and Path(value).is_absolute():
        return Path(value)
    if value or mode == "production":
        raise JournalUnavailable("请配置独立持久卷上的绝对删除日志路径")
    return None


@contextmanager
def open_journal(path):
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as connection:
            connection.execute("PRAGMA synchronous=FULL")
            with connection:
                yield connection
    except sqlite3.Error as exc:
        raise JournalUnavailable("独立删除日志不可用，请检查原日志与挂载") from exc


def initialize(path, db):
    """Explicit first installation on a stopped deployment; import earlier tombstones."""
    if path.exists():
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / "journal.sqlite3"
        staged.touch(mode=0o600)
        backfill(staged, db)
        os.link(staged, path)


def backfill(path, db):
    with open_journal(path) as journal:
        journal.execute("BEGIN IMMEDIATE")
        journal.execute("CREATE TABLE deleted_materials (material_id TEXT PRIMARY KEY NOT NULL)")
        keys = db.scalars(
            select(Material.id).where(Material.deleted.is_(True)).execution_options(yield_per=256)
        )
        journal.executemany(STORE, ((key,) for key in keys))


def record_deletion(material_id):
    path = journal_path()
    if path:
        with open_journal(path) as journal:
            journal.execute(STORE, (material_id,))


def next_keys(path, after):
    with open_journal(path) as journal:
        rows = journal.execute(
            "SELECT material_id FROM deleted_materials WHERE material_id > ? ORDER BY material_id LIMIT 256",
            (after,),
        )
        return [row[0] for row in rows]


def replay_deletions(sessions):
    path = journal_path()
    count = 0
    if not path:
        return count
    after = ""
    while keys := next_keys(path, after):
        with sessions.begin() as db:
            statement = select(Material).where(Material.id.in_(keys), Material.deleted.is_(False))
            for material in db.scalars(statement.order_by(Material.id).with_for_update()):
                erase_material(db, material)
                count += 1
        after = keys[-1]
    return count
