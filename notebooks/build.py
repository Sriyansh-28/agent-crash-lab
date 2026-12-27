"""Build wording_test.ipynb from crashlab/wording.py, so the two never differ."""

import json
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parent / "crashlab" / "wording.py"

INTRO = """# Wording test: does a real model repeat an action after a crash?

Part of `agent-crash-lab`. It runs small local models through Ollama on this machine, so there are
no paid model calls. A T4 GPU is enough.

1. **Runtime > Change runtime type > T4 GPU**, then run the cells in order.
2. Cell 4 runs 5 trials and prints them in full. Read those first.
3. Cell 5 runs the full set. Every trial is saved at once, so after a disconnect in the same
   session you can run the cell again and it carries on.
4. Cell 6 downloads the results. Put the file in the repo as `results/wording.jsonl`."""

SETUP = """# 1. Install the pinned packages and Ollama
!pip install -q strands-agents==1.71.0 ollama==0.6.5
!sudo apt-get install -y -qq zstd > /dev/null
!curl -fsSL https://ollama.com/install.sh | sh > /dev/null 2>&1
!ollama --version"""

START = """# 2. Start Ollama and download the two models
import subprocess, time
server = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(5)
!ollama pull llama3.2:3b 2>&1 | tail -1
!ollama pull qwen3.5:4b 2>&1 | tail -1
!ollama list"""

SHOW = """# 4. Five trials, printed in full
!python wording.py --trials 1 --out sample.jsonl
import json
for line in open("sample.jsonl"):
    row = json.loads(line)
    if (row["model"], row["condition"]) == ("qwen3.5:4b", "current+check"):
        continue  # six were run, five are shown
    print("=" * 80)
    print(row["model"], "|", row["condition"], "| repeated:", row["repeated"], "|", row["calls"])
    for message in row["messages"]:
        print(f"[{message['role']}]", json.dumps(message["content"], ensure_ascii=False))"""

FULL = """# 5. The full set: 30 trials x 3 conditions x 2 models
!python wording.py --trials 30 --out wording.jsonl"""

DOWNLOAD = """# 6. Download the results
from google.colab import files
files.download("wording.jsonl")"""


def cell(kind: str, text: str) -> dict:
    base = {"cell_type": kind, "metadata": {}, "source": text.splitlines(keepends=True)}
    return base | ({"execution_count": None, "outputs": []} if kind == "code" else {})


def notebook() -> dict:
    code = "%%writefile wording.py\n" + SOURCE.read_text("utf-8")
    return {
        "cells": [
            cell("markdown", INTRO),
            cell("code", SETUP),
            cell("code", START),
            cell("markdown", "**3. The test itself**, a copy of `crashlab/wording.py`"),
            cell("code", code),
            cell("code", SHOW),
            cell("code", FULL),
            cell("code", DOWNLOAD),
        ],
        "metadata": {
            "accelerator": "GPU",
            "colab": {"gpuType": "T4"},
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


if __name__ == "__main__":
    text = json.dumps(notebook(), indent=1, ensure_ascii=False) + "\n"
    (HERE / "wording_test.ipynb").write_text(text, "utf-8", newline="\n")
