# Draft comment for crewAIInc/crewAI PR 9844

Not posted. How the numbers were made: `drafts/pr_9844.Dockerfile` and `drafts/pr_9844.py`.
Everything below the line is the comment.

---

I tested this change with a real `SIGKILL` instead of an exception, and it fixed the repeats from #9839 for me.
sajjadanwar0 already showed on that issue that 1.15.55 still has the bug, but had not run this PR.

I applied the three source files from `f7321e24b2020c9d81d9e833258dca64439af063` to the released 1.15.55,
not the whole branch. `runtime.py` needed one line of patch fuzz, because 1.15.55 has a new `_written_by`
line right after the changed block.

The flow is `a -> b -> c` with `on_events=["*"]` and JSON storage. The process is killed once, then a new
process resumes from the latest checkpoint. The numbers are how often each step really ran, one run for
each kill point:

<!-- pr9844 -->
| Killed at | 1.15.55: a, b, c | With this change: a, b, c |
|---|---|---|
| a before | 1, 1, 1 | 1, 1, 1 |
| a after | 2, 1, 1 | 2, 1, 1 |
| a saved | 2, 1, 1 | 1, 1, 1 |
| b before | 2, 1, 1 | 1, 1, 1 |
| b after | 2, 2, 1 | 1, 2, 1 |
| b saved | 2, 2, 1 | 1, 1, 1 |
| c before | 2, 2, 1 | 1, 1, 1 |
| c after | 2, 2, 2 | 1, 1, 2 |
| c saved | 2, 2, 2 | 1, 1, 1 |
<!-- /pr9844 -->

"before" is before the step acts, "after" is after it acts but before the checkpoint, and "saved" is after
the checkpoint. With the change, finished and saved steps no longer run again. Only the step killed at
"after" still repeats, which is expected because no checkpoint could know about it.

I only tested this one flow, not crews or parallel branches.
