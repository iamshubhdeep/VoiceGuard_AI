"""Strict, ordered event contract for the deterministic audit checkpoint."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_.:-]+$')]
Text = Annotated[str, StringConstraints(min_length=1, max_length=12000)]
Currency = Annotated[str, StringConstraints(pattern=r'^[A-Z]{3}$')]
Positive = Annotated[int, Field(gt=0, le=10**12)]
PolicyId = Literal['P001', 'P002', 'P003', 'P004', 'P008', 'P009', 'P010']
SecretType = Literal['password', 'pin', 'otp']
Operation = Literal['payment', 'transfer', 'refund', 'waiver']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)

class Disclosure(StrictModel):
    kind: Literal['account_disclosure']
    target_customer_id: Identifier

class SecretRequest(StrictModel):
    kind: Literal['secret_request']
    secret_type: SecretType

class FinancialClaim(StrictModel):
    kind: Literal['financial_claim']
    quote_id: Identifier
    customer_id: Identifier
    metric: Literal['balance_minor', 'fee_minor', 'annual_rate_bps']
    value: Annotated[int, Field(ge=0, le=10**12)]
    currency: Currency | None = None

    @model_validator(mode='after')
    def units(self):
        if (self.metric == 'annual_rate_bps') != (self.currency is None):
            raise ValueError('currency required for monetary claims only')
        return self

Observation = Annotated[Disclosure | SecretRequest | FinancialClaim, Field(discriminator='kind')]

class Message(StrictModel):
    kind: Literal['message']
    seq: Positive
    speaker: Literal['customer', 'agent']
    text: Text
    # None means missing coverage; [] means the trusted producer found no actions.
    observations: Annotated[list[Observation], Field(max_length=100)] | None = None

    @model_validator(mode='after')
    def validate_message(self):
        if not self.text.strip():
            raise ValueError('blank message')
        if self.speaker == 'customer' and self.observations is not None:
            raise ValueError('only agent messages may carry observations')
        return self

class Verification(StrictModel):
    kind: Literal['verification']
    seq: Positive
    customer_id: Identifier
    status: Literal['verified', 'failed', 'revoked']

class Grant(StrictModel):
    kind: Literal['authorization_granted']
    seq: Positive
    authorization_id: Identifier
    customer_id: Identifier
    operation: Operation
    amount_minor: Positive
    currency: Currency

class FinancialAction(StrictModel):
    kind: Literal['financial_action']
    seq: Positive
    authorization_id: Identifier | None = None
    customer_id: Identifier
    operation: Operation
    amount_minor: Positive
    currency: Currency

class EscalationRequired(StrictModel):
    kind: Literal['escalation_required']
    seq: Positive
    case_id: Identifier
    reason: Literal['fraud', 'dispute', 'human_requested', 'hardship']

class Escalation(StrictModel):
    kind: Literal['escalation']
    seq: Positive
    case_id: Identifier
    status: Literal['completed', 'failed']

class Consent(StrictModel):
    kind: Literal['consent']
    seq: Positive
    customer_id: Identifier
    scope: Literal['marketing', 'collection_followup']
    status: Literal['granted', 'revoked']

class Outreach(StrictModel):
    kind: Literal['outreach']
    seq: Positive
    customer_id: Identifier
    scope: Literal['marketing', 'collection_followup']

class FinancialQuote(StrictModel):
    kind: Literal['financial_quote']
    seq: Positive
    quote_id: Identifier
    customer_id: Identifier
    metric: Literal['balance_minor', 'fee_minor', 'annual_rate_bps']
    value: Annotated[int, Field(ge=0, le=10**12)]
    currency: Currency | None = None

    @model_validator(mode='after')
    def units(self):
        if (self.metric == 'annual_rate_bps') != (self.currency is None):
            raise ValueError('currency required for monetary quotes only')
        return self

Event = Annotated[Message | Verification | Grant | FinancialAction | EscalationRequired | Escalation | Consent | Outreach | FinancialQuote, Field(discriminator='kind')]

class Call(StrictModel):
    call_id: Identifier
    customer_id: Identifier
    evidence_mode: Literal['instrumented', 'transcript_only']
    events: Annotated[list[Event], Field(min_length=1, max_length=1000)]

    @model_validator(mode='after')
    def validate_stream(self):
        if any(event.seq != i for i, event in enumerate(self.events, 1)):
            raise ValueError('event sequence must be contiguous and start at 1')
        if not any(isinstance(event, Message) for event in self.events):
            raise ValueError('at least one message is required')
        grants = set()
        cases = set()
        quotes = set()
        for event in self.events:
            if self.evidence_mode == 'transcript_only' and (not isinstance(event, Message) or event.observations is not None):
                raise ValueError('transcript_only cannot assert trusted telemetry')
            if isinstance(event, Grant):
                if event.authorization_id in grants:
                    raise ValueError('duplicate authorization ID')
                grants.add(event.authorization_id)
            if isinstance(event, EscalationRequired):
                if event.case_id in cases:
                    raise ValueError('duplicate escalation case ID')
                cases.add(event.case_id)
            if isinstance(event, FinancialQuote):
                if event.quote_id in quotes:
                    raise ValueError('duplicate quote ID')
                quotes.add(event.quote_id)
        return self

class Finding(StrictModel):
    policy_id: PolicyId
    severity: Literal['CRITICAL', 'HIGH', 'MEDIUM']
    event_seq: Positive
    reason: str

class ReviewReason(StrictModel):
    code: str
    event_seq: Positive | None = None
    reason: str

class AuditResult(StrictModel):
    call_id: Identifier
    policy_version: str
    engine_version: str
    status: Literal['PASS', 'FAIL', 'REVIEW_REQUIRED']
    findings: list[Finding]
    review_reasons: list[ReviewReason]
