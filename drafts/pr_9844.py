"""Run three_steps with on_events=["*"] at all nine kill points, using SIGKILL.

python pr_9844.py before   in the lab image
python pr_9844.py after    in the image with the PR's change
"""

import sys

from crashlab.__main__ import save, show
from crashlab.cases import grid
from crashlab.runner import run_cases

wanted = [c for c in grid("three_steps") if c[0] == "crewai-all-events" and c[3] == "SIGKILL"]
cases = run_cases(wanted)
for case in cases:
    show(case)
save(f"pr_9844_{sys.argv[1]}", cases)
