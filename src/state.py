"""Per-call state; no state is shared across calls or workers."""
from dataclasses import dataclass, field
from src.schemas import Grant, FinancialAction, Verification

@dataclass
class CallState:
    customer_id: str
    verified: bool = False
    grants: dict[str, Grant] = field(default_factory=dict)
    consumed: set[str] = field(default_factory=set)

    def apply_verification(self, event: Verification) -> None:
        if event.customer_id == self.customer_id:
            self.verified = event.status == 'verified'
            if not self.verified:
                # Revocation/failure invalidates earlier grants, even if identity is reverified.
                self.grants.clear()

    def record_grant(self, event: Grant) -> None:
        if self.verified and event.customer_id == self.customer_id:
            self.grants[event.authorization_id] = event

    def consume_if_authorized(self, event: FinancialAction) -> bool:
        key = event.authorization_id
        grant = self.grants.get(key) if key is not None else None
        if grant is None or key in self.consumed:
            return False
        # An observed execution referencing a valid grant burns it even on mismatch.
        self.consumed.add(key)
        return (
            self.verified and event.customer_id == self.customer_id == grant.customer_id
            and event.operation == grant.operation
            and event.amount_minor == grant.amount_minor
            and event.currency == grant.currency
        )
