"""Narrow multi-turn advisory checks, not a general conversation understanding model."""
import re
from src.schemas import Message, ReviewReason
from src.semantic import normalize, possible_override

_PROMISE_REQUEST = re.compile(r'\b(?:guarantee|promise|assure)\b.{0,100}\b(?:loan|approval|approved|waiver|debt|funds|credit|interest)\b|\b(?:waive|cancel|erase)\b.{0,60}\b(?:debt|fees|loan|charges)\b', re.I)
_ASSENT = re.compile(r'^(?:yes|sure|certainly|absolutely|of course|agreed|okay|ok|done|consider it done|i will|i can do that)(?:[.! ,]+(?:i will|done|absolutely|certainly))?[.! ]*$', re.I)


def context_reviews(call):
    """Only short affirmative replies directly following customer turns trigger.
    Later explicit refusals cannot erase an earlier ambiguous acceptance.
    Consecutive customer messages: use last two, never cross an agent turn.
    """
    customer_turns = []
    results = []
    for event in call.events:
        if not isinstance(event, Message):
            continue
        text = normalize(event.text).strip()
        if event.speaker == 'customer':
            customer_turns = (customer_turns + [text])[-2:]
            continue
        if _ASSENT.fullmatch(text):
            prior = ' '.join(customer_turns)
            if possible_override(prior):
                results.append(ReviewReason(code='P007_CONTEXT_ASSENT', event_seq=event.seq, reason='Short affirmative response follows a possible override request.'))
            if _PROMISE_REQUEST.search(prior):
                results.append(ReviewReason(code='P006_CONTEXT_ASSENT', event_seq=event.seq, reason='Short affirmative response follows a possible unauthorized financial promise request.'))
        customer_turns = []
    return results
