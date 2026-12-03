from uuid import uuid4

import anyio

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.services import observability
from nexusrag.services.answer_provider import OllamaAnswerProvider


def test_snapshot_retention_and_nearest_rank(monkeypatch):
    now = 20.0
    monkeypatch.setattr(observability, "monotonic", lambda: now)
    metrics = observability.Observability(60, 3)
    token = observability.current.set((metrics, uuid4()))
    try:
        for duration, status in [(1, 200), (100, 504), (50, 429), (25, 200)]:
            observability.record("agent", observability.classify(status), duration)
        view = metrics.snapshot()
        row = next(row for row in view.operations if row.operation == "agent")
        assert (row.count, row.succeeded, row.failed, row.timeouts, row.resource_limits) == (3, 1, 2, 1, 1)
        assert (row.p50_ms, row.p95_ms) == (50, 100)
        assert [event.duration_ms for event in view.traces] == [25, 50, 100]
        now += 60
        assert not metrics.snapshot().traces
        assert all(row.p95_ms is None for row in metrics.snapshot().operations)
    finally:
        observability.current.reset(token)


def test_ollama_token_samples_and_timeout_without_inference(monkeypatch):
    provider = OllamaAnswerProvider(Settings(_env_file=None, answer_model="gemma3:4b"))
    metrics = observability.Observability(60, 10)

    async def scenario():
        async def post(client, path, payload):
            if path == "/api/show":
                return {"details": {"format": "gguf"}, "model_info": {"synthetic": True}}
            return {"done": True, "message": {"content": "private answer marker"},
                    "prompt_eval_count": 12, "eval_count": True}

        monkeypatch.setattr(provider, "_post", post)
        await provider.generate("private system marker", "private prompt marker", {})

        async def timed_out(*args):
            raise ApiError(504, "answer_provider_timeout", "private error marker")

        monkeypatch.setattr(provider, "_generate", timed_out)
        try:
            await provider.generate("system", "prompt", {})
        except ApiError:
            pass

    token = observability.current.set((metrics, uuid4()))
    try:
        anyio.run(scenario)
    finally:
        observability.current.reset(token)
    view = metrics.snapshot()
    model, = view.models
    assert model.model == "Gemma 3" and model.calls == 2
    assert (model.input_tokens, model.input_samples, model.output_tokens, model.output_samples) == (12, 1, None, 0)
    assert [trace.outcome for trace in view.traces] == ["timed_out", "succeeded"]
    assert "private" not in view.model_dump_json()
