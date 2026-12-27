# Draft comment for crewAIInc/crewAI PR 9844

Not posted. The results are missing: the PR's code has not been run yet.

I tested this branch (`f7321e24b2020c9d81d9e833258dca64439af063`) with a flow `a -> b -> c` whose process
gets a real `SIGKILL` just after step c has acted. Every step should run once, except c, whose action the
checkpoint cannot know about.

| `on_events=["*"]` | a | b | c |
|---|---|---|---|
| 1.15.55 | 2 | 2 | 2 |
| 1.15.55 with this PR's change | __ | __ | __ |

Over all nine kill points, runs that repeated a step finished before the kill: __ before, __ after.
