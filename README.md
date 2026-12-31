# agent-crash-lab

<!-- headline -->
**When a process was killed right after an action, the resumed run did that action again in 51 of 51 cases.**
<!-- /headline -->

This repo kills an AI agent's process in the middle of a task, restarts it with the framework's own
resume feature, and counts which real actions happened twice and which never happened. The counts come
from a ledger that the framework never touches.

I also tested the message that a model sees after such a crash. Strands says "Tool was interrupted." I
compared it with "This action may already have run. Check before running it again.", on two small open
models run through Ollama:

<!-- wording -->
| Model | What it got | Refunded again | 95% range | Only checked | Used no tool |
| --- | --- | --- | --- | --- | --- |
| llama3.2:3b | current message, no check tool | 30 of 30 | 89% to 100% | 0 | 0 |
| llama3.2:3b | current message, with check tool | 30 of 30 | 89% to 100% | 0 | 0 |
| llama3.2:3b | new message, with check tool | 23 of 30 | 59% to 88% | 6 | 1 |
| qwen3.5:4b | current message, no check tool | 27 of 30 | 74% to 97% | 0 | 3 |
| qwen3.5:4b | current message, with check tool | 27 of 30 | 74% to 97% | 1 | 2 |
| qwen3.5:4b | new message, with check tool | 0 of 30 | 0% to 11% | 29 | 1 |
<!-- /wording -->

- The new message with a read-only check tool stopped every repeat by the Qwen model, but only some by the
  Llama model, which mostly refunded again without checking.
- Adding the check tool and keeping the current message made no measurable difference.
- Whenever a model checked, it did not refund again.

## Results

Each cell is the number of runs in which at least one step was repeated or lost, out of all kill points,
using `SIGKILL`. Repeats that the documentation describes are not counted as wrong.

<!-- grid -->
| Scenario | crewai-default | crewai-all-events | crewai-sigterm | strands-file | strands-snapshot | crewai-default-sqlite | crewai-all-events-sqlite |
|---|---|---|---|---|---|---|---|
| 1. Three steps in a row | 3 of 9 | 8 of 9 | 3 of 9 | 3 of 9 | 8 of 9 |  |  |
| 2. Two parallel branches that join | 4 of 12 | 11 of 12 |  | 5 of 12 | 5 of 12 |  |  |
| 3. A Crew with three tasks, each using a tool | 3 of 9 | 3 of 9 |  |  |  |  |  |
| 4. One Strands turn that calls two tools at once |  |  |  | 3 of 6 | 5 of 6 |  |  |
| 5. Paused for human approval | 5 of 9 | 7 of 9 |  | 2 of 9 | 6 of 9 |  |  |
| 6. Killed twice: in the first run, then in the resume | 6 of 10 | 10 of 10 |  | 6 of 10 | 10 of 10 |  |  |
| 7. CrewAI: JSON storage against SQLite storage | 3 of 9 | 8 of 9 |  |  |  | 3 of 9 | 8 of 9 |
<!-- /grid -->

The [results page](https://sriyansh-28.github.io/agent-crash-lab/) shows every single run, including the `SIGTERM` ones, with the
command that reproduces it.

What the setups are:

| Setup | Meaning |
|---|---|
| `crewai-default` | A checkpoint after each finished step (CrewAI's default) |
| `crewai-all-events` | `on_events=["*"]` |
| `crewai-sigterm` | The default, plus a checkpoint when `SIGTERM` arrives |
| `strands-file` | `FileSessionManager`, which is deprecated but still works |
| `strands-snapshot` | `SnapshotSessionManager`, the recommended one, with its default of saving when the whole call ends |
| `...-sqlite` | The same CrewAI setup, storing checkpoints in SQLite instead of JSON files. The counts were the same at every kill point |

### With the safe action helper

[safe_action.py](crashlab/safe_action.py) gives each action a stable key and looks it up before acting.
This table counts runs with any repeated step.

<!-- helper -->
| Killed | Without the helper | With the helper |
|---|---|---|
| before | 61 of 118 | 0 of 118 |
| after | 118 of 118 | 0 of 118 |
| saved | 53 of 118 | 0 of 118 |
| gap |  | 89 of 118 |

Why 118 here and 51 at the top: the top number counts `SIGKILL` only,
and leaves out the storage comparison and the repeats that the docs describe. This table counts both
signals and includes those.

It adds 2.24 ms to an action (median).
<!-- /helper -->

The `gap` row is the case the helper **cannot** solve: the process dies after the outside action but
before the key is saved. The next process finds no key, so it acts again. Saving the key first only
swaps the problem, because a crash would then lose the action. Only the outside system can close this
gap, by accepting the key and refusing duplicates.

The `gap` runs without a repeat are CrewAI runs under `SIGTERM`, where the worker thread keeps going long
enough to save the key.

### CrewAI can get stuck on SIGTERM

If `SIGTERM` arrives while the main thread is starting a worker thread, CrewAI's signal handler needs a
lock that its own thread already holds. The checkpoint is saved, but the process never exits and ignores
further `SIGTERM`s until it gets `SIGKILL`. This test sends the signal at that worst moment on purpose, so these are not everyday rates.
I reported it as [crewAI issue 11817](https://github.com/crewAIInc/crewAI/issues/11817).

<!-- hang -->
| Setup | Stuck until SIGKILL |
|---|---|
| crewai-default | 0 of 20 |
| crewai-sigterm | 5 of 20 |
| crewai-all-events | 2 of 20 |
<!-- /hang -->

## Run it

```
docker compose up --build
```

This runs the tests and then every scenario with the helper off. It writes to `results/` and calls no
paid service. To run one case:

```
docker compose run --rm lab python -m crashlab three_steps crewai-default c:after SIGKILL
```

Other commands, with the same prefix:

| Command | What it does |
|---|---|
| `python -m crashlab --safe` | Every scenario with the safe action helper |
| `python -m crashlab.timing` | Measures the time the helper adds |
| `python -m crashlab.hang` | Repeats the `SIGTERM` case |
| `python -m crashlab.report` | Rebuilds the results page and the numbers in this file |

The wording test needs a real model. [notebooks/wording_test.ipynb](notebooks/wording_test.ipynb) runs it
on Google Colab with two small local models through Ollama.

## How it works

```mermaid
flowchart LR
    R[runner.py<br>parent process] -->|1. start| C[child.py<br>CrewAI or Strands]
    C -->|does the step| A[action.py]
    A -->|writes a row| L[(ledger<br>SQLite, WAL)]
    A -->|kills itself at the chosen point| X((SIGKILL))
    C -->|saves progress| S[(framework's<br>own storage)]
    R -->|2. start again: resume| C
    R -->|3. count rows| L
    L --> V[verdict.py]
```

A step can be killed at three points:

- `before`: the action has not happened;
- `after`: the action happened, but the framework has not saved that yet;
- `saved`: the framework has done whatever saving it does for that step. With `strands-snapshot` that is
  nothing until the whole call ends.

Verdicts come from the ledger only: `once`, `repeated`, `lost`, `resume_failed`, or `documented` when the
framework's docs say that the step may run again.

If there is no checkpoint yet, the resume starts the task again, because a user would have no other
choice.

## What others did first, and what this adds

None of the basic findings here are my discovery.

- [Call4Agents' crash test leaderboard](https://salahmakboul.github.io/call4agents/leaderboard) already
  covers one approved payment and one crash across six frameworks, and reruns it every month.
- [Resume Means Resume](https://arxiv.org/abs/2608.03836) (Sajjad Khan, 2026) defines what a resume should
  guarantee and measures several frameworks with real `SIGKILL`s, CrewAI among them.
- [Strands' chaos testing](https://strandsagents.com/docs/user-guide/evals-sdk/chaos_testing/) fakes tool
  failures without killing the process.
- [crewAI issue 9839](https://github.com/crewAIInc/crewAI/issues/9839) reported the `on_events=["*"]`
  repeats. [PR 9844](https://github.com/crewAIInc/crewAI/pull/9844) and
  [PR 10015](https://github.com/crewAIInc/crewAI/pull/10015) each propose a fix. I tested only the change
  in PR 9844, on one flow: [results](drafts/3-crewai-pr-9844-test-results.md).
- [crewAI issue 8441](https://github.com/crewAIInc/crewAI/issues/8441) reported that steps finished before
  a human approval are forgotten, and [PR 8461](https://github.com/crewAIInc/crewAI/pull/8461) proposes a fix.
- [Strands issue 5011](https://github.com/strands-agents/harness-sdk/issues/5011) reported finished tools
  marked as interrupted when a run is cancelled. [PR 5012](https://github.com/strands-agents/harness-sdk/pull/5012)
  fixed that and is in 1.71.0. It covers cancelled runs, not killed processes.
- [Strands issue 7102](https://github.com/strands-agents/harness-sdk/issues/7102) asks for tool calls with
  stable keys, the same idea as the helper here.

What this repo adds: a kill at every step and at three points around each action, both signals, a second
kill during the resume, and a test of whether the message a model sees after a crash changes what it does.

## What failed, and what this does not show

- **A scripted model is not a real one.** In every crash scenario the model follows a fixed plan and
  always retries a failed step. Real models may not. Only the wording test uses real models, and only
  two small ones, on one kind of task.
- **The wording test starts from a rebuilt conversation**, not from a real crash. It uses the same
  Strands code that repairs a conversation after one. In every trial the action really had happened, so it
  does not show whether the new wording makes a model skip an action that never did.
- **The new message was only tested together with the check tool**, so I can't say what it does alone. The
  trials of one condition differ only in the order number, the amount and the random seed.
- **No second refund does not always mean good behaviour.** In the "used no tool" trials the model answered
  without looking anything up. Most of those answers said the refund was done, but one Llama answer
  told the customer it had failed.
- **Each grid cell is one run**, not a rate. The parallel scenarios use a two-second delay to fix the
  order, so they do not show what happens when two branches finish at the same moment.
- **`SIGTERM` results depend on timing.** Python cannot stop a worker thread, so after `SIGTERM` CrewAI's
  worker still finishes its action while the main thread is already shutting down.
- **A finished Strands graph starts over.** If the process dies just after the last node is saved, the
  graph counts as finished, so asking it to continue runs every node again. The code that does this says
  it is meant to allow a new run. Check whether the graph had finished before you resume it.
- **The helper shares its database with the ledger.** In real use the outside system and the key store
  are separate, which is exactly why the `gap` case exists.
- The grid ran on one laptop, in Docker under WSL 2. LangGraph has an
  adapter, but it is not in the grid yet.

Exact versions are pinned in [requirements.txt](requirements.txt) and printed in every results file.
