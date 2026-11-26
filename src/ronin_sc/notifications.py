"""Share a BLE notification subscription among telemetry and command replies."""
import asyncio
from contextlib import asynccontextmanager


@asynccontextmanager
async def notifications(session, client, characteristic, listener):
    if not hasattr(session, '_notification_lock'):
        session._notification_lock = asyncio.Lock()
        session._notification_groups = {}
    key = (id(client), characteristic.uuid.lower())
    async with session._notification_lock:
        listeners = session._notification_groups.get(key)
        if listeners is None:
            listeners = {listener}

            def dispatch(sender, value):
                for callback in tuple(listeners):
                    callback(sender, value)

            await asyncio.wait_for(client.start_notify(characteristic, dispatch), 3)
            session._notification_groups[key] = listeners
        else:
            listeners.add(listener)
    try:
        yield
    finally:
        async with session._notification_lock:
            listeners.discard(listener)
            if not listeners:
                session._notification_groups.pop(key, None)
                if session.client is client and client.is_connected:
                    await asyncio.wait_for(client.stop_notify(characteristic), 3)
