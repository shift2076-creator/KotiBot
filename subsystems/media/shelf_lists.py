"""The extra categories a media card can list, such as favorites or most played.

The page names the ones this person turned on (`?lists=a,b`), so a service is asked for nothing that is not
shown. Each answer is kept briefly, per account.
"""
from collections import OrderedDict
from threading import Lock

MAX_ENTRIES = 256


def wanted_lists(value, allowed):
    """The known names in a comma-separated list, in the order `allowed` has them."""
    asked = set(str(value or "")[:200].split(","))

    return tuple(name for name in allowed if name in asked)


class ShelfLists:
    def __init__(self, clock, seconds, failures, note=lambda reason: None):
        self._clock = clock
        self._seconds = seconds
        self._failures = failures
        self._note = note
        self._lock = Lock()
        self._held = OrderedDict()
        self._fetching = {}

    def get(self, key, name, fetch, seconds=None):
        """What `fetch()` lists, kept for `seconds`; the last good answer (else nothing) when the service does not
        give it."""
        with self._lock:
            fetching = self._fetching.setdefault((key, name), Lock())

        with fetching:
            with self._lock:
                hit = self._held.get((key, name))

            if hit and self._clock() - hit[0] < (seconds or self._seconds):
                return hit[1]

            try:
                found = fetch()
            except self._failures as problem:
                self._note(getattr(problem, "reason", "unavailable"))
                # A failure is held too, so it is not asked again on every poll.
                found = hit[1] if hit else []

            with self._lock:
                self._held.pop((key, name), None)
                self._held[(key, name)] = (self._clock(), found)

                while len(self._held) > MAX_ENTRIES:
                    old, _ = self._held.popitem(last=False)
                    self._fetching.pop(old, None)

            return found
