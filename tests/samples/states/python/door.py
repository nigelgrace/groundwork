"""A door that must never be open while locked. This version is safe."""


class Door:
    """A door with a lock."""

    def __init__(self) -> None:
        self.is_open = False
        self.is_locked = False

    def open(self) -> None:
        if not self.is_locked:
            self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def lock(self) -> None:
        if not self.is_open:
            self.is_locked = True

    def unlock(self) -> None:
        self.is_locked = False
