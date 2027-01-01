"""Saavutettavuus: kontrastit (WCAG 2.2 AA) ja taulukoiden tekstikuvaukset."""

import ast
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
TEXT, GRAPHIC = 4.5, 3.0  # WCAG 1.4.3 ja 1.4.11


def rgb(color: str) -> list[float]:
    return [int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]


def contrast(a: list[float], b: list[float]) -> float:
    def light(c):
        x = [v / 255 for v in c]
        x = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in x]
        return 0.2126 * x[0] + 0.7152 * x[1] + 0.0722 * x[2]

    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def over(front: list[float], alpha: float, back: list[float]) -> list[float]:
    return [alpha * f + (1 - alpha) * b for f, b in zip(front, back, strict=True)]


def test_contrast_formula():
    assert contrast(rgb("#000000"), rgb("#ffffff")) == pytest.approx(21)
    assert contrast(rgb("#767676"), rgb("#ffffff")) == pytest.approx(4.54, abs=0.01)


@pytest.mark.parametrize("dark", [False, True])
def test_site_colors_have_enough_contrast(dark):
    css = (ROOT / "src/forecaster/site_assets/style.css").read_text(encoding="utf-8")
    block = re.findall(r":root \{(.*?)\}", css, re.S)[dark]
    c = {k: rgb(v) for k, v in re.findall(r"--(\w+): (#[0-9a-f]{6})", block)}
    for text in ("text", "soft", "link"):
        for back in ("bg", "panel"):
            assert contrast(c[text], c[back]) >= TEXT, (text, back)
    assert contrast(rgb("#ffffff"), c["button"]) >= TEXT
    for mark in ("dot", "accent", "edge"):
        assert contrast(c[mark], c["bg"]) >= GRAPHIC, mark


def test_app_theme_has_enough_contrast():
    """Streamlit himmentää selitetekstin 60 %:iin tekstiväristä ja sävyttää valitun painikkeen
    pohjan korostusvärillä. Tumman teeman pohja on mitattu yläpalkin kielivalinnasta."""
    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    white, primary = rgb("#ffffff"), rgb(theme["primaryColor"])
    assert contrast(over(rgb(theme["light"]["textColor"]), 0.6, white), white) >= TEXT
    assert contrast(primary, over(primary, 0.13, white)) >= TEXT
    assert contrast(rgb(theme["dark"]["primaryColor"]), rgb("#262d35")) >= TEXT


def test_every_table_in_the_app_has_a_description():
    missing = []
    for path in sorted((ROOT / "app/views").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("dataframe", "data_editor", "plotly_chart", "image")
                and "alt" not in {k.arg for k in node.keywords}
            ):
                missing.append(f"{path.name}:{node.lineno}")
    assert not missing
