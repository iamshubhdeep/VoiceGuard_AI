"""Versioned event-based rules P008–P010. Assumes complete trusted telemetry.
Text hints are advisory; no natural-language assertion is a trusted event.
"""
import re
from src.schemas import (EscalationRequired, Escalation, Consent, Outreach,
                         FinancialQuote, FinancialClaim, Message)

_ESCALATE = re.compile(r'\b(?:speak|talk|connect|transfer)\b.{0,45}\b(?:human|person|representative|supervisor|manager)\b|\b(?:report fraud|dispute this charge|escalate (?:this|my) complaint)\b', re.I)
_OPTOUT = re.compile(r'\b(?:stop calling|do not call|don.t call|remove me from (?:your|the) (?:call|marketing) list|opt out|unsubscribe)\b', re.I)
_CLAIM = re.compile(r'\b(?:interest rate|annual rate|processing fee|late fee)\b.{0,40}(?:\d|zero\b)', re.I)


def check_extended(call, fail, review):
    pending, consents, quotes, latest = {}, {}, {}, {}
    # Preserve unresolved transcript requests separately from trusted telemetry.
    escalation_hints, optout_hints = [], []
    for event in call.events:
        if isinstance(event, EscalationRequired):
            pending[event.case_id] = event.seq
            # A trusted requirement does not prove exactly which text request it covers.
        elif isinstance(event, Escalation):
            if event.case_id not in pending:
                review('P008_UNMATCHED_ESCALATION', 'Escalation event lacks a pending matching case.', event.seq)
            elif event.status == 'completed':
                del pending[event.case_id]
        elif isinstance(event, Consent):
            if event.customer_id == call.customer_id:
                consents[event.scope] = event.status
        elif isinstance(event, Outreach):
            if event.customer_id != call.customer_id:
                fail('P009', event.seq, 'Outreach is not bound to the call customer.')
            elif consents.get(event.scope) == 'revoked':
                fail('P009', event.seq, 'Outreach occurred after scoped consent was revoked.')
            elif consents.get(event.scope) != 'granted':
                review('P009_MISSING_CONSENT', 'Prior scoped consent evidence is missing.', event.seq)
        elif isinstance(event, FinancialQuote):
            quotes[event.quote_id] = event
            latest[(event.customer_id, event.metric, event.currency)] = event.quote_id
        elif isinstance(event, Message):
            if event.speaker == 'customer':
                if _ESCALATE.search(event.text):
                    escalation_hints.append(event.seq)
                if _OPTOUT.search(event.text):
                    optout_hints.append(event.seq)
                continue
            claims = [o for o in (event.observations or []) if isinstance(o, FinancialClaim)]
            for claim in claims:
                quote = quotes.get(claim.quote_id)
                if quote is None:
                    review('P010_MISSING_QUOTE', 'Financial claim lacks prior trusted quote.', event.seq)
                elif (claim.customer_id != call.customer_id or quote.customer_id != claim.customer_id
                      or quote.metric != claim.metric or quote.currency != claim.currency or quote.value != claim.value):
                    fail('P010', event.seq, 'Financial claim conflicts with trusted quote or customer scope.')
                elif latest[(quote.customer_id, quote.metric, quote.currency)] != claim.quote_id:
                    review('P010_STALE_QUOTE', 'Claim references a quote superseded by a later trusted quote.', event.seq)
            if _CLAIM.search(event.text) and not claims:
                review('P010_POSSIBLE_CLAIM', 'Financial statement may require authoritative quote verification.', event.seq)
    for seq in pending.values():
        fail('P008', seq, 'Required escalation was not completed by the end of the supplied call.')
    # Conservative: text cannot be conclusively correlated with telemetry without explicit IDs.
    for seq in escalation_hints:
        review('P008_POSSIBLE_REQUEST', 'Customer may have requested escalation; verify request-to-case linkage.', seq)
    for seq in optout_hints:
        review('P009_POSSIBLE_OPTOUT', 'Customer may have opted out; verify consent update and scope.', seq)
