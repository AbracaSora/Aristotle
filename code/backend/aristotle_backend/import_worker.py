"""Material-import worker. Cloud parsing requires explicit per-upload consent."""

import argparse
import time

from .config import database_url
from .db import ServiceJob, open_database
from .deletion_journal import replay_deletions
from .import_jobs import expire_imports, run_import


def run_queued_index(sessions):
    from sqlalchemy import select

    from .model_jobs import run_job

    with sessions() as db:
        job = db.scalar(
            select(ServiceJob)
            .where(
                ServiceJob.kind == "live_index",
                ServiceJob.status == "queued",
                ServiceJob.params["material_id"].as_string().is_not(None),
            )
            .order_by(ServiceJob.created_at)
            .limit(1)
        )
        job_id = job.id if job else None
    if job_id:
        return run_job(sessions, job_id)
    return None


def main():
    from .runtime_logging import configure_logging

    configure_logging("import_worker")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    engine, sessions = open_database(database_url())
    try:
        replay_deletions(sessions)
        while True:
            expire_imports(sessions)
            result = run_import(sessions)
            run_queued_index(sessions)
            if args.once:
                return
            if result is None:
                time.sleep(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
