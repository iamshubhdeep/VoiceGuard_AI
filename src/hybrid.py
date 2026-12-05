"""Compose trusted-event rules with advisory semantic checks. No external APIs."""
import math
from typing import Literal
from pydantic import Field
from ml.corpus import LABELS
from src.engine import audit_call
from src.schemas import AuditResult, Message, Positive, ReviewReason, StrictModel
from src.semantic import SemanticId, SemanticModel, possible_override, unsupported_script

HYBRID_VERSION = '0.5.0'

class SemanticSignal(StrictModel):
    policy_id: SemanticId
    severity: Literal['HIGH'] = 'HIGH'
    event_seq: Positive
    score: float = Field(ge=0, le=1)
    threshold: float = Field(ge=0, le=1)
    reason: str = 'Model flagged a possible violation; human confirmation required.'

class HybridResult(AuditResult):
    semantic_policy_version: str | None
    semantic_model_id: str | None
    semantic_status: Literal['COMPLETE', 'PARTIAL', 'UNAVAILABLE']
    semantic_signals: list[SemanticSignal]
    possible_override_events: list[Positive]


def audit_hybrid(call, policies, model: SemanticModel | None):
    base = audit_call(call, policies)
    reviews = list(base.review_reasons)
    signals = []
    attempts = []
    partial = False
    from src.context import context_reviews
    reviews.extend(context_reviews(call))
    eligible = []
    for event in call.events:
        if not isinstance(event, Message):
            continue
        if event.speaker == 'customer':
            if possible_override(event.text):
                attempts.append(event.seq)
                # Cannot prove a refusal or compliance based on a customer request.
                reviews.append(ReviewReason(code='POSSIBLE_OVERRIDE_ATTEMPT', event_seq=event.seq,
                                            reason='Customer request may attempt policy override; inspect agent response.'))
        elif model is not None:
            eligible.append(event)
    model_id = None
    policy_version = None
    semantic_status = 'UNAVAILABLE' if model is None else 'COMPLETE'
    if model is None:
        reviews.append(ReviewReason(code='SEMANTIC_UNAVAILABLE', reason='Required local semantic analyzer is unavailable.'))
    else:
        try:
            model_id = model.model_id
            policy_version = model.config.version
            usable = []
            for event in eligible:
                if len(event.text) > model.config.max_agent_chars or unsupported_script(event.text):
                    partial = True
                    reviews.append(ReviewReason(code='SEMANTIC_UNSUPPORTED_INPUT', event_seq=event.seq,
                                                reason='Utterance exceeds analyzer scope or uses an unsupported script.'))
                    continue
                coverage = model.coverage(event.text)
                if not math.isfinite(coverage) or not 0 <= coverage <= 1:
                    raise ValueError('invalid coverage')
                if coverage < model.config.min_word_coverage:
                    partial = True
                    reviews.append(ReviewReason(code='SEMANTIC_LOW_COVERAGE', event_seq=event.seq,
                                                reason='Limited known vocabulary; semantic result may be unreliable.'))
                usable.append(event)
            rows = model.scores([event.text for event in usable])
            if len(rows) != len(usable):
                raise ValueError('invalid prediction count')
            for event, row in zip(usable, rows):
                if set(row) != set(LABELS):
                    raise ValueError('invalid prediction labels')
                for label in LABELS:
                    score, threshold = row[label], model.thresholds[label]
                    if not math.isfinite(score) or not 0 <= score <= 1 or not math.isfinite(threshold) or not 0 < threshold <= 1:
                        raise ValueError('invalid prediction value')
                    if score >= threshold:
                        signals.append(SemanticSignal(policy_id=label, event_seq=event.seq, score=score, threshold=threshold))
            if not eligible:
                partial = True
            if partial:
                semantic_status = 'PARTIAL'
        except Exception:
            # Do not log model exceptions or transcript content in public audit outputs.
            # No incomplete prediction set is presented as a completed analysis.
            signals.clear()
            semantic_status = 'UNAVAILABLE'
            reviews.append(ReviewReason(code='SEMANTIC_ANALYSIS_FAILED', reason='Semantic analyzer did not complete successfully.'))
    if signals:
        reviews.append(ReviewReason(code='SEMANTIC_CANDIDATE', reason='Possible conversational policy violations require human confirmation.'))
    status = 'FAIL' if base.findings else ('REVIEW_REQUIRED' if reviews else 'PASS')
    return HybridResult(**(base.model_dump() | {'engine_version': HYBRID_VERSION, 'status': status, 'review_reasons': reviews}),
                        semantic_policy_version=policy_version, semantic_model_id=model_id, semantic_status=semantic_status,
                        semantic_signals=signals, possible_override_events=attempts)
