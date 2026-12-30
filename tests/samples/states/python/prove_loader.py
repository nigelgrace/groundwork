"""Follow the route: start loading, then fail."""

import asyncio

from loader import Loader


async def broken():
    raise OSError


loader = Loader()
asyncio.run(loader.load(broken))
if loader.loading and loader.error:
    print("REACHED: loading and failed")
