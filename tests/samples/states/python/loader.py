"""A file loader with three separate values for one state."""

import asyncio


class Loader:
    """Loads a file, but can end up both loading and failed."""

    def __init__(self) -> None:
        self.loading = False
        self.error = None
        self.data = None

    async def load(self, fetch) -> None:
        self.loading = True
        try:
            self.data = await fetch()
            self.loading = False
        except OSError:
            self.error = "failed"

    def retry_allowed(self) -> bool:
        return self.error is not None and not self.loading


async def main() -> None:
    loader = Loader()

    async def broken():
        await asyncio.sleep(0)
        raise OSError

    await loader.load(broken)
    print(loader.loading, loader.error)
