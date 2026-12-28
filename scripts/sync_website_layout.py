"""Rebuild the browser demo data with the desktop's effective ua forms."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from geezkey.core.labialized import family_with_ua, ua_available
from geezkey.core.layout_v2 import BUNDLED_V2_PATH
from geezkey.core.vowels import get_vowel_sequences


def render():
    layout = json.loads(BUNDLED_V2_PATH.read_text(encoding="utf-8"))
    if ua_available(get_vowel_sequences(layout)):
        for layer in layout["layers"].values():
            for key, value in layer.items():
                if isinstance(value, list):
                    layer[key] = family_with_ua(value)
    return "const layout =\n" + json.dumps(layout, indent=2, ensure_ascii=False) + ";\n"


if __name__ == "__main__":
    (ROOT / "website/layout.js").write_text(render(), encoding="utf-8")
