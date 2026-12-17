"""Lepotilan esto: pyyntö asetetaan lohkon alussa ja vapautetaan lopussa myös virheessä."""

import pytest

from forecaster.power import AWAKE_FLAGS, ES_CONTINUOUS, ES_DISPLAY_REQUIRED, keep_awake


def test_keep_awake_sets_and_releases():
    calls = []
    with keep_awake(lambda f: calls.append(f) or 1) as ok:
        assert ok
        assert calls == [AWAKE_FLAGS]
        assert AWAKE_FLAGS & ES_DISPLAY_REQUIRED  # Modern Standby alkaa näytön sammuessa
    assert calls == [AWAKE_FLAGS, ES_CONTINUOUS]


def test_keep_awake_releases_on_error():
    calls = []
    with pytest.raises(RuntimeError), keep_awake(lambda f: calls.append(f) or 1):
        raise RuntimeError("vaihe kaatui")
    assert calls[-1] == ES_CONTINUOUS


def test_keep_awake_failure_does_not_break_run():
    def broken(flags):
        raise OSError("ei tukea")

    with keep_awake(broken) as ok:
        assert not ok
    calls = []
    with keep_awake(lambda f: calls.append(f) or 0) as ok:  # 0 = Windows hylkäsi pyynnön
        assert not ok
    assert calls == [AWAKE_FLAGS]  # ei vapautusta, kun asetus epäonnistui
