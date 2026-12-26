"""Shared receiver pacing for the optional loopback comparison."""
import asyncio
import time

from relay import BLOCK

RATE = 4 * BLOCK


class Pacer:
    def __init__(self):
        self.deadline = 0.0

    def reserve(self, size, now):
        self.deadline = max(now, self.deadline) + size / RATE
        return self.deadline - now


# One event loop serializes reservations across parallel uploads.
pacer = Pacer()


async def app(scope, receive, send):
    from relay.api import app as receiver

    async def paced():
        event = await receive()
        if event.get("body"):
            await asyncio.sleep(pacer.reserve(len(event["body"]), time.monotonic()))
        return event

    await receiver(scope, paced if scope["type"] == "http" else receive, send)
