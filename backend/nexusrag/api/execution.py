from collections.abc import Awaitable, Callable
from typing import TypeVar

from anyio import create_task_group, sleep
from fastapi import Request

from nexusrag.errors import ApiError

T = TypeVar("T")


async def while_connected(request: Request, operation: Callable[[], Awaitable[T]], cancelled: ApiError) -> T:
    result = None
    failure = None
    async with create_task_group() as tasks:
        async def cancel_on_disconnect():
            while not await request.is_disconnected():
                await sleep(0.15)
            tasks.cancel_scope.cancel()

        tasks.start_soon(cancel_on_disconnect)
        try:
            result = await operation()
        except ApiError as error:
            failure = error
        finally:
            tasks.cancel_scope.cancel()
    if failure is not None:
        raise failure
    if result is None:
        raise cancelled
    return result
