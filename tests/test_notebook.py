"""The Colab notebook must hold the same code as crashlab/wording.py."""

import json
import runpy
from pathlib import Path

NOTEBOOKS = Path(__file__).parent.parent / "notebooks"


def test_notebook_is_up_to_date() -> None:
    built = runpy.run_path(str(NOTEBOOKS / "build.py"))["notebook"]()
    saved = json.loads((NOTEBOOKS / "wording_test.ipynb").read_text("utf-8"))
    assert saved == built, "run: python notebooks/build.py"
