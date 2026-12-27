"""Run an action at most once for each key, as long as the key gets saved."""

from collections.abc import Callable

from crashlab.ledger import Ledger


def run_once(ledger: Ledger, key: str, action: Callable[[], str]) -> str:
    """Return the saved result if this key is done, otherwise act and save it.

    The key must be the same after a restart, so build it from the run and the
    step, never from a random id or the time.

    What this cannot solve: if the process dies after action() but before
    save_result(), the key is missing and the action runs again. Only the outside
    system can close that gap, by accepting the key and refusing duplicates.
    """
    saved = ledger.saved_result(key)
    if saved is not None:
        return saved
    result = action()
    ledger.save_result(key, result)
    return result
