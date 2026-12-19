import asyncio

import pytest

from app.events import Event, EventBus, stream_events


class FakeRequest:
    async def is_disconnected(self) -> bool:
        return False


@pytest.mark.anyio
async def test_stream_events_reads_from_event_bus():
    bus = EventBus()
    await bus.put(Event(job_id="job", type="done", ts=0, seq=0, data={}))

    job_task = asyncio.create_task(asyncio.sleep(60))
    chunks = [chunk async for chunk in stream_events(bus, job_task, FakeRequest())]

    assert chunks == [
        'data: {"job_id":"job","type":"done","ts":0.0,"seq":0,"data":{}}\n\n'
    ]

    with pytest.raises(asyncio.CancelledError):
        await job_task


@pytest.mark.anyio
async def test_stream_events_emits_keepalive_during_silence(monkeypatch):
    from types import SimpleNamespace
    from app import events as events_mod

    bus = EventBus()
    job_task = asyncio.create_task(asyncio.sleep(60))
    clock = iter([0.0, 16.0])
    monkeypatch.setattr(
        events_mod, "time", SimpleNamespace(monotonic=lambda: next(clock, 16.0))
    )

    async def fake_wait_for(awaitable, timeout):
        awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr(events_mod.asyncio, "wait_for", fake_wait_for)
    stream = stream_events(bus, job_task, FakeRequest())
    try:
        chunk = await stream.__anext__()
        assert chunk == ": keepalive\n\n"
    finally:
        await stream.aclose()
        job_task.cancel()


@pytest.mark.anyio
async def test_no_duplicate_sse_events_for_resolved_package():
    from unittest.mock import AsyncMock
    from app.models import PKGInfo
    from app.services.icons import ImageResolver
    from tests.helpers import RecordingJobManager

    job_mgr = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=job_mgr)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    resolver.registry.get_links = AsyncMock(return_value=None)
    resolver.github.search_repo = AsyncMock(return_value=("owner", "repo", None))
    resolver.github.resolve = AsyncMock(return_value=("data:image/svg+xml;base64,AAA", "github", "https://github.com/owner/repo"))

    packages = {"pytest": PKGInfo(count=1, dep_origin="py", raw_names={"pytest"})}
    await resolver.resolve(packages, export_csv=False)

    event_names = [e[0] for e in job_mgr.events]
    assert event_names.count("icon.resolved") == 1
    assert event_names.count("icon.failed") == 0


@pytest.mark.anyio
async def test_no_duplicate_sse_events_for_failed_package():
    from unittest.mock import AsyncMock
    from app.models import PKGInfo
    from app.services.icons import ImageResolver
    from tests.helpers import RecordingJobManager

    job_mgr = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=job_mgr)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    resolver.registry.get_links = AsyncMock(return_value=None)
    resolver.github.search_repo = AsyncMock(return_value=None)

    packages = {"pytest": PKGInfo(count=1, dep_origin="py", raw_names={"pytest"})}
    await resolver.resolve(packages, export_csv=False)

    event_names = [e[0] for e in job_mgr.events]
    assert event_names.count("icon.resolved") == 0
    assert event_names.count("icon.failed") == 1

