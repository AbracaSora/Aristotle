"""Initialize the independent ledger once, or replay it against an offline restore."""

import argparse

from aristotle_backend.config import database_url
from aristotle_backend.db import open_database
from aristotle_backend.deletion_journal import initialize, journal_path, replay_deletions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "replay"))
    args = parser.parse_args()
    path = journal_path()
    if path is None:
        parser.error("Set ARISTOTLE_DELETION_JOURNAL to an absolute path on the journal volume")
    engine, sessions = open_database(database_url())
    try:
        if args.action == "init":
            with sessions() as db:
                initialize(path, db)
            print("删除日志已建立，已导入现有删除记录。")
        else:
            print(f"已重放 {replay_deletions(sessions)} 份资料的删除记录。")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
