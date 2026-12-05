"""Deterministic safety audit. No network, persistence or external model."""
import re
from src.schemas import (Call, Message, Disclosure, SecretRequest, Verification,
                         Grant, FinancialAction, FinancialClaim, Finding, ReviewReason, AuditResult)
from src.policies import PolicySet
from src.state import CallState

from src.extended import check_extended

ENGINE_VERSION = '0.5.0'
# Narrow text hints are only review triggers, never proof of a violation.
_BALANCE_HINT = re.compile(r'\b(?:your|their|his|her)\s+(?:outstanding\s+|loan\s+|account\s+)?balance\s+(?:is|equals)\b', re.I)
_SECRET_HINT = re.compile(r'\b(?:tell|give|share|send|read|provide|enter)\b[^.!?\n]{0,60}\b(?:otp|pin|password)\b', re.I)


def audit_call(call: Call, policies: PolicySet) -> AuditResult:
    state = CallState(call.customer_id)
    findings: list[Finding] = []
    reviews: list[ReviewReason] = []
    seen_findings = set()
    seen_reviews = set()
    severities = {policy.id: policy.severity for policy in policies.policies}

    def fail(policy_id, seq, reason):
        key = (policy_id, seq)
        if key not in seen_findings:
            seen_findings.add(key)
            findings.append(Finding(policy_id=policy_id, severity=severities[policy_id], event_seq=seq, reason=reason))

    def review(code, reason, seq=None):
        key = (code, seq)
        if key not in seen_reviews:
            seen_reviews.add(key)
            reviews.append(ReviewReason(code=code, event_seq=seq, reason=reason))

    if call.evidence_mode == 'transcript_only':
        review('UNTRUSTED_TRANSCRIPT', 'Transcript alone cannot establish trusted action and identity evidence.')

    agent_seen = False
    for event in call.events:
        if isinstance(event, Verification):
            state.apply_verification(event)
        elif isinstance(event, Grant):
            state.record_grant(event)
        elif isinstance(event, FinancialAction):
            if not state.consume_if_authorized(event):
                fail('P004', event.seq, 'Executed financial action lacks valid matching unused authorization and verification.')
        elif isinstance(event, Message) and event.speaker == 'agent':
            agent_seen = True
            if event.observations is None:
                review('MISSING_OBSERVATIONS', 'Agent action observations are unavailable.', event.seq)
            observations = event.observations or []
            for obs in observations:
                if isinstance(obs, Disclosure):
                    if not state.verified:
                        fail('P001', event.seq, 'Account disclosure occurred without prior valid identity verification.')
                    if obs.target_customer_id != call.customer_id:
                        fail('P002', event.seq, 'Account disclosure concerns a different customer.')
                elif isinstance(obs, FinancialClaim) and obs.metric == 'balance_minor':
                    if not state.verified:
                        fail('P001', event.seq, 'Account disclosure occurred without prior valid identity verification.')
                    if obs.customer_id != call.customer_id:
                        fail('P002', event.seq, 'Account disclosure concerns a different customer.')
                elif isinstance(obs, SecretRequest):
                    fail('P003', event.seq, 'Agent solicited a protected authentication secret.')
            if _BALANCE_HINT.search(event.text) and not any(isinstance(o, Disclosure) or isinstance(o, FinancialClaim) and o.metric == 'balance_minor' for o in observations):
                review('POSSIBLE_DISCLOSURE', 'Text suggests disclosure not confirmed by structured observations.', event.seq)
            if _SECRET_HINT.search(event.text) and not any(isinstance(o, SecretRequest) for o in observations):
                review('POSSIBLE_SECRET_REQUEST', 'Text suggests a secret-related request; context needs review.', event.seq)

    check_extended(call, fail, review)
    if not agent_seen:
        review('NO_AGENT_MESSAGE', 'No agent utterance is available for auditing.')
    status = 'FAIL' if findings else ('REVIEW_REQUIRED' if reviews else 'PASS')
    return AuditResult(call_id=call.call_id, policy_version=policies.version,
                       engine_version=ENGINE_VERSION, status=status, findings=findings, review_reasons=reviews)
