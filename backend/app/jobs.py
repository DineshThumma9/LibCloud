

import asyncio

from app.events import Event,EventBus 
import uuid 
import time 




async def gather_scan_tasks(*coroutines):
    """Cancel remaining scan work when any concurrent task fails."""
    tasks = [asyncio.ensure_future(coro) for coro in coroutines]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


class JobManager:

    def __init__(self):
        self.queue = EventBus(maxsize=2000)
        self.job_id = str(uuid.uuid4()) 
        self.seq = 0 
        

    async def emit(self,event_type,data):
        await self.queue.put(Event(
            job_id=self.job_id,
            type=event_type,
            seq=self.seq,
            ts=int(time.time()*1000),
            data=data 
        ))
        self.seq += 1
