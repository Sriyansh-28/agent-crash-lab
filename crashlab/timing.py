"""How much time the safe action helper adds to one action. python -m crashlab.timing"""

import json
import tempfile
import time
from pathlib import Path
from statistics import median

from crashlab.action import Context, act

ACTIONS = 500


def median_ms(safe: bool) -> float:
    times = []
    with tempfile.TemporaryDirectory() as folder:
        for number in range(ACTIONS):
            ctx = Context(f"run{number}", 0, f"{folder}/ledger.db", folder, "", "", safe)
            started = time.perf_counter()
            act(ctx, "a")
            times.append((time.perf_counter() - started) * 1000)
    return median(times)


def main() -> None:
    without, with_helper = median_ms(False), median_ms(True)
    data = {
        "actions": ACTIONS,
        "median_ms_without": round(without, 3),
        "median_ms_with": round(with_helper, 3),
        "added_ms": round(with_helper - without, 3),
    }
    path = Path(__file__).parent.parent / "results" / "helper_time.json"
    path.write_text(json.dumps(data, indent=2) + "\n", "utf-8")
    print(data)


if __name__ == "__main__":
    main()
