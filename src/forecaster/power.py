"""Lepotilan esto pitkien ajojen ajaksi (Windows).

Ajastettu viikkoajo pysähtyi 2026-12-14 noin neljäksi tunniksi, kun kone siirtyi valmiustilaan
(Modern Standby) noin 30 s ajon alun jälkeen; koko ajan DuckDB-kanta oli ajon käytössä.
SetThreadExecutionState pyytää järjestelmää ja näyttöä pysymään hereillä niin kauan kuin
pyyntö on voimassa (näyttö pysyy päällä ajon ajan). Modern Standby alkaa yleensä näytön
sammuessa, joten näyttöpyyntö on mukana. Toimivuutta tällä koneella ei ole todennettu.
Pyyntö ei estä käyttäjän itse käynnistämää lepotilaa (kansi, virtapainike). Muilla
käyttöjärjestelmillä ei tehdä mitään.
"""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable, Iterator

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
AWAKE_FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED


def _windows_setter() -> Callable[[int], int] | None:
    if sys.platform != "win32":
        return None
    import ctypes

    return ctypes.windll.kernel32.SetThreadExecutionState


@contextlib.contextmanager
def keep_awake(setter: Callable[[int], int] | None = None) -> Iterator[bool]:
    """Pitää järjestelmän hereillä lohkon ajan. Palauttaa True, jos pyyntö onnistui.
    Epäonnistuminen ei kaada ajoa (ajo vain voi venyä lepotilan takia)."""
    setter = setter or _windows_setter()
    ok = False
    if setter is not None:
        with contextlib.suppress(Exception):
            ok = bool(setter(AWAKE_FLAGS))
    try:
        yield ok
    finally:
        if ok:
            with contextlib.suppress(Exception):
                setter(ES_CONTINUOUS)
