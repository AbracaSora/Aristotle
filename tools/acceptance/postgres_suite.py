"""Run the integration suite against an empty, disposable PostgreSQL instance."""

import os
import subprocess
import sys
from pathlib import Path

from release_smoke import ROOT, scratch_postgres


def main(report):
    with scratch_postgres() as url:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                "--junitxml",
                str(report),
                "tests/integration",
            ],
            cwd=ROOT,
            env={**os.environ, "ARISTOTLE_TEST_DATABASE_URL": url},
            timeout=1100,
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
