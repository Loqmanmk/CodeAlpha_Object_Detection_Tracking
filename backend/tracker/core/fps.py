"""Moving-average FPS meter.

An average over the last N frames reacts to slowdowns within a second but
does not flicker like an instantaneous 1/dt reading would.
"""

import time
from collections import deque
from collections.abc import Callable


class FpsMeter:
    """Frames per second over a sliding window of recent frame times."""

    def __init__(self, window: int = 30, clock: Callable[[], float] = time.perf_counter) -> None:
        self._times: deque[float] = deque(maxlen=max(2, window + 1))
        self._clock = clock

    def tick(self) -> float:
        """Mark that a frame was processed and return the updated FPS."""
        self._times.append(self._clock())
        return self.fps

    @property
    def fps(self) -> float:
        """Current average; 0 until two frames have been seen."""
        if len(self._times) < 2:
            return 0.0
        elapsed = self._times[-1] - self._times[0]
        return (len(self._times) - 1) / elapsed if elapsed > 0 else 0.0

    def reset(self) -> None:
        """Start measuring from scratch."""
        self._times.clear()
