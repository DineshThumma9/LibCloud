import asyncio
import time
from asyncio import Queue, Task
from fastapi.requests import Request
from app.models import Event,Error

SSE_POLL_SECONDS = 2.0
SSE_KEEPALIVE_SECONDS = 15.0


async def stream_events(queue: Queue, job_task: Task, request: Request):
    last_sent = time.monotonic()
    try:
        while True:
            if await request.is_disconnected():
                job_task.cancel()
                break

            try:
                event = await asyncio.wait_for(queue.get(), timeout=SSE_POLL_SECONDS)
            except asyncio.TimeoutError:
                now = time.monotonic()
                if now - last_sent >= SSE_KEEPALIVE_SECONDS:
                    yield ": keepalive\n\n"
                    last_sent = now
                continue

            last_sent = time.monotonic()
            yield f"data: {event.model_dump_json()}\n\n"

            if event.type and event.type in ("done", "error"):
                break

    except Exception as e:
        yield f"data: {Event(job_id='', type='error', ts=time.time(), seq=0, data=Error(phase='stream_error', message=str(e), retryable='false')).model_dump_json()}\n\n"
    finally:
        job_task.cancel()


class EventBus(Queue):
    """Queue carrying job events from the pipeline to the SSE stream."""
