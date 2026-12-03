import json
from hashlib import sha256
from hmac import digest, new

import jwt
from pydantic import ValidationError

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.schemas.approvals import ProposalBinding


def _key(settings: Settings, purpose: bytes) -> bytes:
    return digest(settings.signing_key().encode(), b"nexusrag:approvals:v1:" + purpose, "sha256")


def issue_receipt(settings: Settings, binding: ProposalBinding) -> str:
    return jwt.encode(binding.model_dump(mode="json"), _key(settings, b"receipt"), algorithm="HS256")


def read_receipt(settings: Settings, receipt: str) -> ProposalBinding:
    try:
        return ProposalBinding.model_validate(jwt.decode(receipt, _key(settings, b"receipt"), algorithms=["HS256"]))
    except (jwt.InvalidTokenError, ValidationError):
        raise ApiError(422, "approval_receipt_invalid", "The proposal receipt is invalid. Run a new investigation.") from None


def evidence_digest(model) -> str:
    data = json.dumps(model.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def decision_seal(settings: Settings, receipt: str, actor_id, decision: str) -> str:
    data = f"{actor_id}:{decision}:{receipt}".encode()
    return new(_key(settings, b"decision"), data, sha256).hexdigest()
