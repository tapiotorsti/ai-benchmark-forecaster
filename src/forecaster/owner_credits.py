"""Testien omistajien lupansa ehtona vaatimat lähdemerkinnät.

Merkintä näkyy jokaisen sivun alareunassa, Data ja lähteet -sivulla, avustajan vastauksissa,
ennustekirjan README:ssä ja diagnostiikkaraportissa, ja se kulkee julkisen kannan mukana (taulu
`source_credits`). Mercorin lupa ei kata maksullista käyttöä (siihen ei vastattu).

Lisää tähän vain omistajan kirjallisesti hyväksymä teksti sellaisenaan: sitä ei käännetä.
"""

from __future__ import annotations

from typing import NamedTuple


class OwnerCredit(NamedTuple):
    text: str
    url: str


OWNER_CREDITS: dict[str, OwnerCredit] = {
    "apex_agents": OwnerCredit(
        "Source: Mercor, APEX-Agents", "https://www.mercor.com/apex/apex-agents-leaderboard/"
    ),
}


def links() -> list[str]:
    """Merkinnät Markdown-linkkeinä."""
    return [f"[{c.text}]({c.url})" for c in OWNER_CREDITS.values()]
