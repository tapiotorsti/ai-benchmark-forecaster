"""Vanhentuneiden pakettimoduulien poisto ennen tuontia (Streamlit Community Cloud).

Pilvessä uusi commit päivittää tiedostot käynnissä olevaan prosessiin. Pääskripti luetaan
uudelleen, mutta jo tuodut `forecaster`-moduulit voivat jäädä vanhoiksi, jolloin uusi
pääskripti kutsuu funktiota, jota vanhassa moduulissa ei ole (AttributeError). Tämä
tarkistaa jokaisella ajolla, onko jokin paketin tiedosto muuttunut latauksen jälkeen, ja
poistaa silloin paketin moduulit, jotta seuraava `import` lukee ne levyltä. Vain
standardikirjastoa, koska tämä ajetaan ennen paketin tuontia.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

STAMP = "_loaded_at"


def _package_modules(package: str) -> list[str]:
    return [n for n in sys.modules if n == package or n.startswith(package + ".")]


def drop_if_stale(package: str = "forecaster") -> bool:
    """Poistaa paketin moduulit, jos jokin niiden tiedostoista on muuttunut latauksen
    jälkeen. Palauttaa True, kun moduulit poistettiin."""
    root = sys.modules.get(package)
    if root is None:
        return False
    loaded_at = getattr(root, STAMP, None)
    if loaded_at is None:
        return False  # mark_loaded() asettaa leiman tuonnin jälkeen
    for name in _package_modules(package):
        f = getattr(sys.modules[name], "__file__", None)
        try:
            if f and Path(f).stat().st_mtime > loaded_at:
                break
        except OSError:  # tiedosto poistettu tai siirretty: ladataan uudelleen
            break
    else:
        return False
    for name in _package_modules(package):
        del sys.modules[name]
    return True


def mark_loaded(package: str = "forecaster") -> None:
    """Leimaa paketin latausajan, ellei sitä ole jo leimattu."""
    root = sys.modules.get(package)
    if root is not None and getattr(root, STAMP, None) is None:
        setattr(root, STAMP, time.time())
