"""Dashboardin kielet: suomi ja englanti.

Tekstit kirjoitetaan käyttökohtaan pareina `tr(lang, "suomeksi", "in English")`, jotta
kieliversiot pysyvät rinnakkain ja ne voi katselmoida yhdessä. Tämä moduuli ei tuo
Streamlitia: `data.py` ja `charts.py` saavat kielen parametrina, sivut kutsulla `ui.lang()`.
"""

from __future__ import annotations

LANGS: dict[str, str] = {"fi": "Suomi", "en": "English"}
DEFAULT = "fi"


def tr(lang: str, fi: str, en: str) -> str:
    """Teksti valitulla kielellä (tuntematon kieli → suomi)."""
    return en if lang == "en" else fi
