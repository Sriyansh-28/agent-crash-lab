"""CrewAI 1.15.55 can deadlock in its SIGTERM handler. Linux, no model call.

Prints "stuck" if the process is still alive 20 seconds after SIGTERM.
"""

import os
import signal
import subprocess
import sys
import tempfile

CHILD = """
import os, signal, sys, time
from crewai import Flow
from crewai.flow.flow import start
from crewai.state.checkpoint_config import CheckpointConfig

class F(Flow):
    @start()
    def step(self):
        os.kill(os.getpid(), signal.SIGTERM)  # the main thread is still starting this worker
        time.sleep(2)

F(checkpoint=CheckpointConfig(location=sys.argv[1], on_events=["SIGTERM"])).kickoff()
"""

stuck = 0
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
for _ in range(RUNS):
    with tempfile.TemporaryDirectory() as folder:
        child = subprocess.Popen(
            [sys.executable, "-c", CHILD, folder],
            env=os.environ | {"CREWAI_DISABLE_TELEMETRY": "true", "CREWAI_TRACING_ENABLED": "false"},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            print("exited with", child.wait(timeout=20))
        except subprocess.TimeoutExpired:
            stuck += 1
            files = [name for _, _, names in os.walk(folder) for name in names]
            print("stuck, checkpoint files written:", files)
            child.send_signal(signal.SIGKILL)
            child.wait()
print(f"stuck in {stuck} of {RUNS}")
