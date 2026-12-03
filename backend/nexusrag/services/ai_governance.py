from collections import deque
from contextlib import asynccontextmanager
import logging
from threading import Lock
from time import monotonic

import anyio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from nexusrag.errors import ApiError
from nexusrag.models.identity import User
from nexusrag.services.audit import record_event

logger = logging.getLogger("nexusrag")
WINDOW_SECONDS = 60
MAX_TRACKED_USERS = 2048


class AiGovernance:
    def __init__(self, settings):
        self.settings = settings
        self._lock = Lock()
        self._requests = {}
        self._active = 0

    def acquire(self, user_id, operation):
        if (operation == "investigate" and not self.settings.ai_investigations_enabled
                or operation == "answer" and not self.settings.ai_generation_enabled):
            raise ApiError(403, "ai_policy_denied", "This AI operation is disabled by policy.")
        now = monotonic()
        with self._lock:
            if self._active >= self.settings.ai_concurrent_requests:
                raise ApiError(503, "ai_request_busy", "The local AI request budget is busy.")
            for key, recent in list(self._requests.items()):
                while recent and recent[0] <= now - WINDOW_SECONDS:
                    recent.popleft()
                if not recent:
                    del self._requests[key]
            if user_id not in self._requests and len(self._requests) >= MAX_TRACKED_USERS:
                raise ApiError(503, "ai_request_busy", "The local AI request budget is busy.")
            recent = self._requests.setdefault(user_id, deque())
            if len(recent) >= self.settings.ai_requests_per_minute:
                raise ApiError(429, "ai_rate_limited", "The AI request limit has been reached.",
                               {"Retry-After": str(max(1, int(recent[0] + WINDOW_SECONDS - now) + 1))})
            recent.append(now)
            self._active += 1

    def release(self):
        with self._lock:
            self._active -= 1

    def wrap_provider(self, provider):
        if provider is None or not self.settings.ai_generation_enabled:
            return None
        return _BudgetProvider(provider, self.settings.ai_max_prompt_bytes)


class _BudgetProvider:
    def __init__(self, provider, limit):
        self.provider = provider
        self.limit = limit

    async def generate(self, system, prompt, schema):
        if len(system.encode("utf-8")) + len(prompt.encode("utf-8")) > self.limit:
            raise ApiError(422, "ai_prompt_budget", "The AI prompt exceeds the configured budget.")
        return await self.provider.generate(system, prompt, schema)


async def audit_ai(database, user_id, correlation, events):
    def persist():
        with database.sessions() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            actor = db.get(User, user_id)
            for action, outcome in events:
                record_event(db, correlation, action, outcome, actor_id=actor.id if actor else None)
            db.commit()

    with anyio.CancelScope(shield=True):
        try:
            await anyio.to_thread.run_sync(persist)
        except SQLAlchemyError:
            logger.warning("ai_audit_unavailable", extra={"request_fields": {"request_id": str(correlation)}})


_DENIAL_EVENTS = {
    "ai_policy_denied", "ai_request_busy", "ai_rate_limited", "ai_prompt_budget", "mcp_database_unavailable",
}


@asynccontextmanager
async def governed_request(state, user_id, correlation, operation):
    governance = state.ai_governance
    acquired = False
    try:
        governance.acquire(user_id, operation)
        acquired = True
        yield
    except ApiError as error:
        if error.code in _DENIAL_EVENTS:
            name = "ai_mcp_login_required" if error.code == "mcp_database_unavailable" else error.code
            await audit_ai(state.database, user_id, correlation, [(name, "denied")])
        raise
    finally:
        if acquired:
            governance.release()
