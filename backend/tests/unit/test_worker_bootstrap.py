"""Regression: the Celery worker process must be able to use every model on its own.

In CI the worker failed with NoReferencedTableError because it never imported the auth models.
The test suite itself imports everything, so this runs in a fresh interpreter.
"""

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]


def test_worker_process_configures_all_mappers() -> None:
    code = (
        "import app.worker.celery_app, app.worker.tasks.knowledge, app.worker.tasks.email\n"
        "from sqlalchemy.orm import configure_mappers\n"
        "from app.db import Base\n"
        "configure_mappers()\n"
        "for table in Base.metadata.tables.values():\n"
        "    for fk in table.foreign_keys:\n"
        "        fk.column  # raises NoReferencedTableError if a model is missing\n"
        "print('ok')\n"
    )
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().endswith("ok")
