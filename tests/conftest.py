"""Shared test set-up."""
import pytest


@pytest.fixture(autouse=True)
def _factcheck_record_in_tmp(tmp_path_factory, monkeypatch):
    """The pipeline's record of fact checks lives in the channel's data folder: tests keep theirs apart."""
    from newsreel import factcheck
    f = tmp_path_factory.mktemp('factchecks') / 'factchecks.json'
    monkeypatch.setattr(factcheck, '_ledger_file', lambda: f)
