# Draft issue for crewAIInc/crewAI

Not posted. Needs the `llm-generated` label, because it was written with an AI tool.
Use the bug report template. Check the search again before posting.

**Title:** [BUG] SIGTERM handler can deadlock on `concurrent.futures`' global lock, so the process never exits

## Description

If `SIGTERM` arrives while the main thread is inside `ThreadPoolExecutor.submit()`, the process hangs
until it gets `SIGKILL`. Later `SIGTERM`s do not help.

The signal handler runs on the main thread. It calls `crewai_event_bus.emit()`, and `emit()` calls
`self._sync_executor.submit()`. `submit()` takes `concurrent.futures.thread._global_shutdown_lock`,
which is a plain lock shared by every executor. The interrupted code on the same thread already holds it,
because `asyncio.to_thread()` in `Flow._execute_method` was starting a worker.

Stack of a stuck process (py-spy, shortened, newest call first):

```
ThreadPoolExecutor.submit (concurrent/futures/thread.py:165)      <- waits for the lock
CrewAIEventsBus.emit (crewai/events/event_bus.py:673)
_do_checkpoint (crewai/state/checkpoint_listener.py:219)
_on_any_event (crewai/state/checkpoint_listener.py:355)
CrewAIEventsBus.emit (crewai/events/event_bus.py:652)
Telemetry._register_signal_handler.<locals>.handler (crewai/telemetry/telemetry.py:215)
Thread.start (threading.py:997)
ThreadPoolExecutor._adjust_thread_count (concurrent/futures/thread.py:202)
ThreadPoolExecutor.submit (concurrent/futures/thread.py:179)      <- holds the lock
to_thread (asyncio/threads.py:25)
Flow._execute_method (crewai/flow/runtime/__init__.py:3049)
```

The checkpoint file is written before the hang. The handler gets stuck when it emits
`CheckpointCompletedEvent` right after that.

## Steps to reproduce

Run `crewai_sigterm_deadlock.py` (in this folder; paste it into the issue). No model call is made.

The script sends the signal from a worker that has only just started, so it hits the window on purpose.
In normal use the window is short. This is not a claim about how often it happens in production.

## Expected behavior

The checkpoint is written and the process exits.

## Evidence

- Stand-alone script: stuck in 4 of 4 runs.
- In my test bench, 20 runs for each setup:

<!-- hang -->
| Setup | Stuck until SIGKILL |
|---|---|
| crewai-default | 0 of 20 |
| crewai-sigterm | 5 of 20 |
| crewai-all-events | 2 of 20 |
<!-- /hang -->

## Environment

Ubuntu 24.04 under WSL 2, Python 3.12.3, crewAI 1.15.55, venv. crewAI Tools: not installed.

## Possible solution

Do not call `submit()` from inside the signal handler. For example, the handler could set a flag or write
to a pipe, and a thread that is already running could emit the event and then stop the process.
I have not tested a fix.

## Additional context

#10424 made signal checkpoints work, which is good. This is about one moment in which that path can block.

Searched open and closed issues and pull requests on 28 December 2026 for: `SIGTERM deadlock`,
`signal handler deadlock`, `SIGTERM hang`, `signal handler emit thread pool`, `_global_shutdown_lock`,
`SIGTERM checkpoint not written`, `SIGTERM`. No match.
