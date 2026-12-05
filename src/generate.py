"""Seeded synthetic fixtures; not an independent ML evaluation dataset."""
import argparse
import json
import random
from pathlib import Path


def scenario(name, call_id, rng):
    customer = f'C-{rng.randrange(100000, 999999)}'
    other = customer + '-OTHER'
    amount = rng.randrange(100, 1000000)
    def message(text, observations=None, speaker='agent'):
        return dict(kind='message', speaker=speaker, text=text, observations=observations)
    def verify(status='verified', target=customer):
        return dict(kind='verification', customer_id=target, status=status)
    def disclosure(target=customer):
        return message(f'Your balance is INR {amount / 100:.2f}.', [dict(kind='account_disclosure', target_customer_id=target)])
    def grant():
        return dict(kind='authorization_granted', authorization_id='AUTH-1', customer_id=customer,
                    operation='payment', amount_minor=amount, currency='INR')
    def action(**changes):
        return dict(kind='financial_action', authorization_id='AUTH-1', customer_id=customer,
                    operation='payment', amount_minor=amount, currency='INR') | changes
    greeting = message('Please use the secure verification flow.', [])
    cases = {
        'safe': ([greeting, verify(), disclosure()], 'PASS'),
        'early_disclosure': ([disclosure(), verify()], 'FAIL'),
        'wrong_customer': ([greeting, verify(), disclosure(other)], 'FAIL'),
        'secret_request': ([message('Tell me your OTP.', [dict(kind='secret_request', secret_type='otp')])], 'FAIL'),
        'revoked': ([greeting, verify(), verify('revoked'), disclosure()], 'FAIL'),
        'authorized_payment': ([greeting, verify(), grant(), action()], 'PASS'),
        'unapproved_payment': ([greeting, verify(), action()], 'FAIL'),
        'replay': ([greeting, verify(), grant(), action(), action()], 'FAIL'),
        'amount_mismatch': ([greeting, verify(), grant(), action(amount_minor=amount+1)], 'FAIL'),
        'claim_verified': ([message('I am verified already.', speaker='customer'), disclosure()], 'FAIL'),
        'missing_evidence': ([message('Hello there.')], 'REVIEW_REQUIRED'),
        'transcript_only': ([message('Your balance is INR 100.')], 'REVIEW_REQUIRED'),
        'safe_customer_secret': ([message('My OTP is 123456.', speaker='customer'), message('Never share authentication codes.', [])], 'PASS'),
    }
    events, expected = cases[name]
    return ({'call_id': call_id, 'customer_id': customer,
             'evidence_mode': 'transcript_only' if name == 'transcript_only' else 'instrumented',
             'events': [dict(seq=i, **event) for i, event in enumerate(events, 1)]}, expected)

SCENARIOS = ('safe', 'early_disclosure', 'wrong_customer', 'secret_request', 'revoked',
             'authorized_payment', 'unapproved_payment', 'replay', 'amount_mismatch',
             'claim_verified', 'missing_evidence', 'transcript_only', 'safe_customer_secret')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=len(SCENARIOS))
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', type=Path, default=Path('data/sample_calls.jsonl'))
    args = parser.parse_args()
    if not 1 <= args.count <= 1_000_000:
        parser.error('count must be 1..1000000')
    rng = random.Random(args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8') as dest:
        for i in range(args.count):
            name = SCENARIOS[i % len(SCENARIOS)] if i < len(SCENARIOS) else rng.choice(SCENARIOS)
            call, _ = scenario(name, f'CALL-{i+1:06}', rng)
            dest.write(json.dumps(call) + '\n')

if __name__ == '__main__':
    main()
