# Draft issue for strands-agents/harness-sdk

Not posted. Use the bug report template. Their CONTRIBUTING asks people to wait for a maintainer before
starting significant work, so this offers no pull request.

**Title:** [BUG] A finished parallel tool call is lost if the process is killed before the other calls finish

## Description

One model turn calls two tools at once. The first finishes and the second is still running when the process
is killed. After a restart with the same session, the model is told "Tool was interrupted." for both calls,
including the one that finished. A model that retries interrupted tools then repeats a finished action.

#5012 fixed this for cancelled runs, by saving the finished results before the cancellation goes on. A
killed process cannot do that, because the results are written as one message after the whole batch.

## Steps to reproduce

    docker compose run --rm lab python -m crashlab two_tools strands-file slow:before SIGKILL

The fast tool finishes, then the process gets `SIGKILL` two seconds later, before the slow tool acts.

## Expected behavior

After the restart, the finished call keeps its real result and only the other one is marked as interrupted.

## Actual behavior

    fast=2 slow=1

The model here is scripted and always retries, so this shows what the model is told, not how often a real
model would repeat the call.

## Environment

strands-agents 1.71.0, Python 3.12, Linux, `FileSessionManager`. `SnapshotSessionManager` with its default
settings gives the same counts, because it saves only when the invocation ends, as its docs say.

## Possible solution

Save each finished result as it arrives, for example in the session's internal state, and use it when
the orphaned tool call is repaired. #7102 asks for a wider version of this.

## Search

Searched open and closed issues and pull requests on 28 December 2026 for: `"Tool was interrupted"`,
`session crash duplicate tool`, `parallel tool results lost process killed`, `concurrent tools persist
result each`, `tool result saved after batch`, `SIGKILL`, `session resume repeats tool`, `partial tool
results session`, `idempotency tool`. Closest: #5011, #5012, #7102, #4340.
