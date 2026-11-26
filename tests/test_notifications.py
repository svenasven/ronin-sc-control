import asyncio
from types import SimpleNamespace

from ronin_sc.notifications import notifications


def test_live_telemetry_and_command_listener_share_subscription():
    async def run():
        events = []

        async def start(channel, callback):
            client.callback = callback
            events.append('subscribe')

        async def stop(channel):
            events.append('unsubscribe')

        client = SimpleNamespace(is_connected=True, start_notify=start, stop_notify=stop)
        session = SimpleNamespace(client=client)
        channel = SimpleNamespace(uuid='FFF4')
        async with notifications(session, client, channel, lambda _, value: events.append(('atti', value))):
            async with notifications(session, client, channel, lambda _, value: events.append(('command', value))):
                client.callback(channel, 1)
            client.callback(channel, 2)
            assert sorted(events[1:3]) == [('atti', 1), ('command', 1)]
            assert events[3:] == [('atti', 2)]
        assert events[0] == 'subscribe' and events[-1] == 'unsubscribe'
        assert len(events) == 5

    asyncio.run(run())
