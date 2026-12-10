"""Vanhentuneiden moduulien poisto (Streamlit Cloud: uusi commit käynnissä olevaan prosessiin)."""

import importlib
import importlib.util
import os
import sys
import time

import pytest

from tests.test_dashboard import PROJECT_ROOT

spec = importlib.util.spec_from_file_location(
    "stale_modules", PROJECT_ROOT / "app" / "stale_modules.py"
)
stale_modules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stale_modules)

PKG = "fakepkg_stale"


@pytest.fixture
def pkg(tmp_path, monkeypatch):
    d = tmp_path / PKG
    d.mkdir()
    (d / "__init__.py").write_text("", encoding="utf-8")
    (d / "ui.py").write_text("def old():\n    return 1\n", encoding="utf-8")
    old = time.time() - 100
    for f in d.iterdir():
        os.utime(f, (old, old))
    monkeypatch.syspath_prepend(str(tmp_path))
    yield d
    for name in [n for n in sys.modules if n.startswith(PKG)]:
        del sys.modules[name]


def test_changed_module_is_reloaded(pkg):
    """Uusi pääskripti kutsuu funktiota, joka on lisätty jo tuotuun moduuliin."""
    ui = importlib.import_module(f"{PKG}.ui")
    stale_modules.mark_loaded(PKG)
    assert stale_modules.drop_if_stale(PKG) is False  # mikään ei muuttunut

    (pkg / "ui.py").write_text("def old():\n    return 1\n\ndef new():\n    return 2\n",
                               encoding="utf-8")  # fmt: skip
    future = time.time() + 5  # mtime selvästi leiman jälkeen
    os.utime(pkg / "ui.py", (future, future))
    assert not hasattr(sys.modules[f"{PKG}.ui"], "new")
    assert stale_modules.drop_if_stale(PKG) is True
    assert PKG not in sys.modules and f"{PKG}.ui" not in sys.modules
    ui = importlib.import_module(f"{PKG}.ui")
    assert ui.new() == 2
    past = time.time() - 10  # testissä mtime asetettiin tulevaisuuteen; palautetaan
    os.utime(pkg / "ui.py", (past, past))
    stale_modules.mark_loaded(PKG)
    assert stale_modules.drop_if_stale(PKG) is False  # uusi leima


def test_unstamped_or_missing_package_is_left_alone(pkg):
    assert stale_modules.drop_if_stale("not_imported_pkg") is False
    importlib.import_module(f"{PKG}.ui")
    assert stale_modules.drop_if_stale(PKG) is False  # ei leimaa → ei päätelmää
    assert f"{PKG}.ui" in sys.modules
