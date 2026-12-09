"""Test configuration and fixtures."""
import os
import tempfile

import pytest

# Airflow reads its config when imported. Give it an empty home before any
# test module imports it, so a config on the developer's machine cannot
# change what the tests see.
os.environ["AIRFLOW_HOME"] = tempfile.mkdtemp(prefix="airflow-home-")
os.environ.pop("AIRFLOW_CONFIG", None)


@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    """Set test environment variables for all tests."""
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "test_key_123")
    monkeypatch.setenv("FRED_API_KEY", "test_fred_key_456")
