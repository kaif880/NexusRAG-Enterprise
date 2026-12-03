"""Private request-scoped MCP worker. Only the fixed local launcher supplies its binding."""

import os
import sys
from threading import BoundedSemaphore

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from nexusrag.config.settings import Settings
from nexusrag.embeddings.model import EmbeddingModel
from nexusrag.errors import ApiError
from nexusrag.mcp_transport import bounded_worker_stdin
from nexusrag.models.documents import Document
from nexusrag.repositories.database import Database
from nexusrag.repositories.mcp_database import bind_worker_scope, require_restricted_worker
from nexusrag.schemas.mcp import BINDING_ENV, MAX_RESULT_BYTES, TOOL_SCHEMAS, DocumentLookup, LocalBinding, ToolHealth
from nexusrag.security.worker_limits import apply_worker_limits
from nexusrag.security.worker_access import restrict_python_access
from nexusrag.services.agent_tools import AgentTools
from nexusrag.services.authentication import unauthorized
from nexusrag.services.identity import load_user
from nexusrag.services import investigation_sources


INCIDENT_TOOLS = {
    "incident_details": investigation_sources.lookup,
    "similar_incidents": investigation_sources.similar,
    "resolution_history": investigation_sources.resolution_history,
    "incident_knowledge": investigation_sources.knowledge_search,
}


def failure(status: int) -> types.CallToolResult:
    return types.CallToolResult(content=[], is_error=True, structured_content={"status": status})


def create_server(tools: AgentTools, isolation):
    slot = BoundedSemaphore(1)

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=name, input_schema=inputs.model_json_schema(),
                       output_schema=output.model_json_schema(),
                       annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False))
            for name, (inputs, output) in TOOL_SCHEMAS.items()
        ])

    async def call_tool(ctx, params):
        name = params.name
        if name not in TOOL_SCHEMAS:
            return failure(422)
        try:
            args = TOOL_SCHEMAS[name][0].model_validate(params.arguments or {})
        except ValueError:
            return failure(422)
        if not slot.acquire(blocking=False):
            return failure(503)
        try:
            try:
                with anyio.fail_after(25):
                    if name == "knowledge_search":
                        result = await tools.search(args)
                    elif name in INCIDENT_TOOLS:
                        result = await tools.read(
                            lambda db, actor: INCIDENT_TOOLS[name](db, actor, args.incident_id), incident=True,
                        )
                    elif name == "document_lookup":
                        def lookup(db, actor):
                            item = db.execute(select(
                                Document.id.label("document_id"), Document.title, Document.collection_id,
                                Document.current_version_id,
                            ).where(Document.id == args.document_id)).mappings().one_or_none()
                            if item is None:
                                raise ApiError(404, "document_resource_not_found", "The requested document was not found.")
                            return DocumentLookup.model_validate(item)

                        result = await tools.read(lookup)
                    elif name == "service_health":
                        result = await tools.read(lambda db, actor: ToolHealth(status="ready", isolation=isolation))
                    else:
                        raise ApiError(422, "mcp_tool_not_allowed", "Choose an allowed tool.")
                    if len(result.model_dump_json().encode("utf-8")) > MAX_RESULT_BYTES:
                        raise ApiError(503, "mcp_result_limit", "The tool result was too large.")
                response = types.CallToolResult(content=[], structured_content=result.model_dump(mode="json"))
            except TimeoutError:
                response = failure(504)
            except ApiError as error:
                response = failure(error.status if error.status in {401, 403, 404, 422, 503, 504} else 503)
            except Exception:
                response = failure(503)
            return response
        finally:
            slot.release()

    return Server("nexusrag-read-only", on_list_tools=list_tools, on_call_tool=call_tool)


async def main():
    binding = LocalBinding.model_validate_json(os.environ.pop(BINDING_ENV, ""))
    job = apply_worker_limits(binding.cpu_seconds, binding.memory_mib)
    url = make_url(binding.database_url.get_secret_value())
    if url.drivername != "postgresql+psycopg" or url.host not in {"127.0.0.1", "::1"} or url.query:
        raise ValueError("The local worker requires a loopback PostgreSQL configuration.")
    model = EmbeddingModel(Settings(_env_file=None, embedding_threads=1))
    restrict_python_access(model.directory)
    # Native libpq uses only the configured numeric loopback endpoint and does
    # not need TLS client certificates or a GSS service discovery on this path.
    database = Database(url.update_query_dict({"sslmode": "disable", "gssencmode": "disable"}))
    try:
        with database.engine.begin() as connection:
            connection.execute(text("SET LOCAL statement_timeout = '5s'"))
            require_restricted_worker(connection)
        def authenticate(db):
            bind_worker_scope(db, binding.user_id, binding.family_id)
            actor = load_user(db, binding.user_id, restricted=True)
            if actor is None or not actor.is_active:
                raise unauthorized()
            return actor

        tools = AgentTools(database, authenticate,
                           binding.request_id, model,
                           None, binding.embeddings_enabled, audit_denials=False)
        isolation = ("windows_job" if job is not None else "windows_parent_only") if sys.platform == "win32" else "posix_rlimit"
        server = create_server(tools, isolation)
        with bounded_worker_stdin(binding.frame_bytes) as stdin:
            async with stdio_server(stdin=stdin) as (read, write):
                await server.run(read, write, server.create_initialization_options())
    finally:
        database.close()
        if job is not None:
            job.Close()


if __name__ == "__main__":
    try:
        anyio.run(main)
    except Exception:
        raise SystemExit(1) from None
