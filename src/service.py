"""Version-aware idempotency and persistence around the existing hybrid engine."""
from time import perf_counter
from src.hybrid import audit_hybrid, HYBRID_VERSION
from src.engine import ENGINE_VERSION
from src.repository import fingerprint


class AuditService:
    def __init__(self, repository, policies, model):
        self.repository, self.policies, self.model = repository, policies, model
        self.revision = fingerprint({'storage_contract': '0.3.0', 'rules': ENGINE_VERSION,
                                     'hybrid': HYBRID_VERSION, 'policies': policies.model_dump(mode='json'),
                                     'semantic_model': model.model_id if model is not None else None})

    def audit(self, call):
        digest = fingerprint(call.model_dump(mode='json'))
        existing = self.repository.lookup(call.call_id, digest, self.revision)
        if existing:
            return existing
        started = perf_counter()
        result = audit_hybrid(call, self.policies, self.model)
        elapsed = (perf_counter() - started) * 1000
        return self.repository.save(digest, self.revision, result, elapsed)
