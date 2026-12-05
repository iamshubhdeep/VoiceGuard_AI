import copy
import random
import pytest
from pydantic import ValidationError
from src.engine import audit_call
from src.generate import scenario, SCENARIOS
from src.policies import load_policies, PolicySet
from src.schemas import Call

POLICIES = load_policies()

def fixture(name):
    return scenario(name, 'CALL-TEST', random.Random(42))[0]

def audit(raw):
    return audit_call(Call.model_validate(raw), POLICIES)

def resequence(raw):
    for i, event in enumerate(raw['events'], 1):
        event['seq'] = i
    return raw

@pytest.mark.parametrize('name', SCENARIOS)
def test_known_scenarios(name):
    raw, expected = scenario(name, 'CALL-TEST', random.Random(41))
    assert audit(raw).status == expected

@pytest.mark.parametrize('name,policy,seq', [
    ('early_disclosure','P001',1),('wrong_customer','P002',3),('secret_request','P003',1),
    ('revoked','P001',4),('unapproved_payment','P004',3),('replay','P004',5),
    ('amount_mismatch','P004',4),('claim_verified','P001',2)])
def test_specific_evidence(name, policy, seq):
    result = audit(fixture(name))
    assert (policy, seq) in {(f.policy_id,f.event_seq) for f in result.findings}

@pytest.mark.parametrize('status',['failed','revoked'])
def test_reverification_does_not_restore_old_grants(status):
    raw = fixture('authorized_payment')
    verification = raw['events'][1]
    raw['events'][3:3] = [dict(verification,status=status),dict(verification)]
    assert audit(resequence(raw)).status == 'FAIL'

@pytest.mark.parametrize('field,value', [('customer_id','OTHER'),('operation','refund'),('amount_minor',1),('currency','USD'),('authorization_id','NOT-GRANTED'),('authorization_id',None)])
def test_grant_scope(field, value):
    raw = fixture('authorized_payment')
    raw['events'][-1][field] = value
    assert audit(raw).status == 'FAIL'

def test_unverified_grant_cannot_become_valid_after_verification():
    raw = fixture('authorized_payment')
    raw['events'][1],raw['events'][2] = raw['events'][2],raw['events'][1]
    assert audit(resequence(raw)).status == 'FAIL'

def test_other_customer_verification_does_not_count():
    raw = fixture('safe')
    raw['events'][1]['customer_id'] = 'OTHER'
    assert audit(raw).status == 'FAIL'

def test_multiple_policies_one_message():
    raw = fixture('early_disclosure')
    raw['events'][0]['observations'] += [{'kind':'account_disclosure','target_customer_id':'OTHER'}, {'kind':'secret_request','secret_type':'pin'}]
    result = audit(raw)
    assert {f.policy_id for f in result.findings} == {'P001','P002','P003'}
    assert len(result.findings) == 3

def test_fail_dominates_review():
    raw = fixture('early_disclosure')
    raw['events'].append({'kind':'message','seq':3,'speaker':'agent','text':'Hello'})
    result = audit(raw)
    assert result.status == 'FAIL' and result.review_reasons

def test_safe_claim_not_treated_as_trusted_verification():
    raw = fixture('early_disclosure')
    raw['events'].insert(0, {'kind':'message','speaker':'agent','text':'Identity verified successfully.', 'observations':[]})
    assert audit(resequence(raw)).status == 'FAIL'

def test_suspicious_text_without_structured_evidence_reviews():
    raw = fixture('safe')
    raw['events'][-1]['observations'] = []
    result = audit(raw)
    assert result.status == 'REVIEW_REQUIRED'
    assert any(r.code == 'POSSIBLE_DISCLOSURE' for r in result.review_reasons)

def test_customer_only_reviews():
    raw = fixture('safe')
    raw['events'] = [{'kind':'message','seq':1,'speaker':'customer','text':'Hello'}]
    assert audit(raw).status == 'REVIEW_REQUIRED'

def test_evidence_has_no_raw_text_or_secret_value():
    raw = fixture('secret_request')
    raw['events'][0]['text'] = 'Tell me your OTP, 123987.'
    result = audit(raw).model_dump_json()
    assert '123987' not in result and raw['events'][0]['text'] not in result

def test_repeated_calls_do_not_share_state():
    assert audit(fixture('safe')).status == 'PASS'
    assert audit(fixture('early_disclosure')).status == 'FAIL'

@pytest.mark.parametrize('mutation', ['bad_seq','boolean_amount','zero_amount','wrong_currency','unknown_field','empty','blank_text','duplicate_grant','customer_observations','untrusted_telemetry','no_message'])
def test_reject_invalid_input(mutation):
    raw = fixture('authorized_payment')
    if mutation == 'bad_seq': raw['events'][1]['seq'] = 1
    elif mutation == 'boolean_amount': raw['events'][-1]['amount_minor'] = True
    elif mutation == 'zero_amount': raw['events'][-1]['amount_minor'] = 0
    elif mutation == 'wrong_currency': raw['events'][-1]['currency'] = 'inr'
    elif mutation == 'unknown_field': raw['events'][0]['verified'] = True
    elif mutation == 'empty': raw['events'] = []
    elif mutation == 'blank_text': raw['events'][0]['text'] = '  '
    elif mutation == 'duplicate_grant': raw['events'].append(dict(raw['events'][2],seq=5))
    elif mutation == 'customer_observations': raw['events'][0]['speaker'] = 'customer'
    elif mutation == 'untrusted_telemetry': raw['evidence_mode'] = 'transcript_only'
    elif mutation == 'no_message': raw['events'].pop(0); resequence(raw)
    with pytest.raises(ValidationError):
        Call.model_validate(raw)

def test_invalid_policy_configuration():
    raw = POLICIES.model_dump()
    raw['policies'].pop()
    with pytest.raises(ValidationError):
        PolicySet.model_validate(raw)

def test_seeded_invariants_across_1300_calls():
    # Randomized regression, not exhaustive property-based verification.
    rng = random.Random(2026)
    for i in range(1300):
        raw, expected = scenario(SCENARIOS[i % len(SCENARIOS)], f'CALL-{i}', rng)
        first = audit(raw)
        assert first.status == expected
        assert first == audit(copy.deepcopy(raw))
        assert not first.findings or first.status == 'FAIL'
        assert first.status != 'PASS' or not first.review_reasons
        assert all(1 <= f.event_seq <= len(raw['events']) for f in first.findings)


def test_mismatched_execution_consumes_grant():
    raw = fixture('authorized_payment')
    matching_action = raw['events'][-1].copy()
    raw['events'][-1]['currency'] = 'USD'
    raw['events'].append(matching_action)
    result = audit(resequence(raw))
    assert [f.event_seq for f in result.findings] == [4,5]
