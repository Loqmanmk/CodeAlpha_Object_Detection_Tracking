"""Generic name -> builder registry behind every factory.

Factory + Registry: YAML names a component (``detector.name: yolo``) and the
registry maps it to a builder. Adding an implementation means one new class
plus one ``register`` call; the pipeline never changes (Open/Closed).
"""

from collections.abc import Callable


class Registry[T]:
    """A typed mapping of component names to builders."""

    def __init__(self, kind: str) -> None:
        self._kind = kind
        self._entries: dict[str, T] = {}

    def register(self, name: str, entry: T) -> None:
        """Add ``entry`` under ``name``; duplicate names are a programming error."""
        if name in self._entries:
            msg = f"{self._kind} {name!r} is already registered"
            raise ValueError(msg)
        self._entries[name] = entry

    def decorator(self, name: str) -> Callable[[T], T]:
        """Return a decorator form of ``register``."""

        def _wrap(entry: T) -> T:
            self.register(name, entry)
            return entry

        return _wrap

    def get(self, name: str) -> T:
        """Look up ``name`` or fail with the list of valid choices."""
        try:
            return self._entries[name]
        except KeyError:
            msg = f"unknown {self._kind} {name!r}; available: {', '.join(self.names())}"
            raise KeyError(msg) from None

    def names(self) -> list[str]:
        """Return registered names, sorted for stable error messages."""
        return sorted(self._entries)
