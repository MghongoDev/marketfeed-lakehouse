"""Files that hold secrets must stay out of git."""
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

SECRET_FILES = [
    ".env",
    ".env.r2",
    "api_keys.txt",
    "config/airflow.cfg",
]


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
@pytest.mark.parametrize("path", SECRET_FILES)
def test_secret_file_is_git_ignored(path):
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", path],
        cwd=REPO_ROOT,
    )

    assert result.returncode == 0, f"{path} is not ignored by git"
