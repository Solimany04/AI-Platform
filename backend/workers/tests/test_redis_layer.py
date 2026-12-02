"""
Regression test for the Redis channel layer (D-31). Runs only with
REDIS_URL set (the second pytest step in CI).

With redis-py 8, channels-redis raised "Timeout reading from redis" after
5 seconds of waiting for a message, which crashed every idle PC worker's
WebSocket. The load test found it; requirements.txt pins redis below 8.
"""

import asyncio
import os

import pytest
from channels_redis.core import RedisChannelLayer

REDIS_URL = os.environ.get("REDIS_URL")


@pytest.mark.skipif(not REDIS_URL, reason="needs a real Redis (REDIS_URL)")
@pytest.mark.asyncio
async def test_an_idle_channel_keeps_waiting():
    layer = RedisChannelLayer(hosts=[REDIS_URL])
    channel = await layer.new_channel()
    # Longer than channels-redis's 5 second blocking read: nothing arrives,
    # so only our own timeout may end the wait, not an error from Redis.
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(layer.receive(channel), timeout=7)
    await layer.send(channel, {"type": "still.alive"})
    assert (await layer.receive(channel))["type"] == "still.alive"
    await layer.flush()
