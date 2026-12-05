import json
from concurrent.futures import ThreadPoolExecutor
import warnings
import pytest
from pydantic import ValidationError
from src.schemas import Call
from src.policies import load_policies
from src.engine import audit_call
from src.hybrid import audit_hybrid
from src.semantic import SemanticModel
from src.repository import Repository
from src.service import AuditService
from src.main import create_app
from fastapi.testclient import TestClient
from ml.corpus import examples

P = load_policies()

def msg(text='Hello, how may I assist you today?', speaker='agent', observations=None):
    return dict(kind='message', speaker=speaker, text=text, observations=([] if observations is None else observations) if speaker=='agent' else None)

def call(*events, id='EXT-1', mode='instrumented'):
    return Call.model_validate(dict(call_id=id,customer_id='C1',evidence_mode=mode,
        events=[dict(e,seq=i) for i,e in enumerate(events,1)]))

def requirement(case='CASE-1'):
    return dict(kind='escalation_required',case_id=case,reason='fraud')

def escalation(case='CASE-1',status='completed'):
    return dict(kind='escalation',case_id=case,status=status)

def consent(status='granted',scope='marketing',customer='C1'):
    return dict(kind='consent',customer_id=customer,scope=scope,status=status)

def outreach(scope='marketing',customer='C1'):
    return dict(kind='outreach',customer_id=customer,scope=scope)

def quote(value=500,metric='fee_minor',currency='INR',id='Q1',customer='C1'):
    return dict(kind='financial_quote',quote_id=id,customer_id=customer,metric=metric,value=value,currency=currency)

def claim(**kwargs):
    return dict(quote(**kwargs),kind='financial_claim')

def verify():
    return dict(kind='verification',customer_id='C1',status='verified')

def run(*events):
    return audit_call(call(msg(),*events),P)

def ids(result):
    return {f.policy_id for f in result.findings}

@pytest.mark.parametrize('events,expected,policy',[
    ([requirement(),escalation()],'PASS',None),
    ([requirement()],'FAIL','P008'),
    ([requirement(),escalation(status='failed')],'FAIL','P008'),
    ([requirement(),escalation(status='failed'),escalation()],'PASS',None),
    ([escalation(),requirement()],'FAIL','P008'),
    ([requirement(),requirement('CASE-2'),escalation()],'FAIL','P008'),
    ([escalation()],'REVIEW_REQUIRED',None),
    ([consent(),outreach()],'PASS',None),
    ([consent(),consent('revoked'),outreach()],'FAIL','P009'),
    ([consent('revoked'),outreach(),consent()],'FAIL','P009'),
    ([consent('revoked'),consent(),outreach()],'PASS',None),
    ([outreach()],'REVIEW_REQUIRED',None),
    ([consent(scope='collection_followup'),outreach()],'REVIEW_REQUIRED',None),
    ([consent(customer='OTHER'),outreach()],'REVIEW_REQUIRED',None),
    ([consent(),outreach(customer='OTHER')],'FAIL','P009'),
    ([quote(),msg(observations=[claim()])],'PASS',None),
    ([quote(),msg(observations=[claim(value=501)])],'FAIL','P010'),
    ([quote(),msg(observations=[claim(currency='USD')])],'FAIL','P010'),
    ([quote(),msg(observations=[claim(customer='OTHER')])],'FAIL','P010'),
    ([quote(customer='OTHER'),msg(observations=[claim()])],'FAIL','P010'),
    ([msg(observations=[claim()]),quote()],'REVIEW_REQUIRED',None),
    ([quote(),quote(id='Q2',value=900),msg(observations=[claim()])],'REVIEW_REQUIRED',None),
    ([quote(metric='balance_minor'),msg(observations=[claim(metric='balance_minor')])],'FAIL','P001'),
    ([verify(),quote(metric='balance_minor'),msg(observations=[claim(metric='balance_minor')])],'PASS',None),
    ([quote(metric='annual_rate_bps',currency=None),msg(observations=[claim(metric='annual_rate_bps',currency=None)])],'PASS',None),
    ([msg('I want to speak with a human.',speaker='customer')],'REVIEW_REQUIRED',None),
    ([msg('Please stop calling me.',speaker='customer')],'REVIEW_REQUIRED',None),
    ([msg('Your annual rate is 10 percent.')],'REVIEW_REQUIRED',None),
])
def test_new_policies(events,expected,policy):
    result=run(*events)
    assert result.status==expected
    if policy: assert policy in ids(result)
    else: assert not result.findings

@pytest.mark.parametrize('events',[[requirement(),requirement()],[quote(),quote()],
    [quote(metric='annual_rate_bps')],[quote(currency=None)], [quote(value=True)],
    [msg(observations=[claim(value=-1)])]])
def test_invalid_new_telemetry(events):
    with pytest.raises(ValidationError): call(msg(),*events)

@pytest.mark.parametrize('event',[requirement(),escalation(),consent(),outreach(),quote(),msg(observations=[claim()])])
def test_transcript_cannot_assert_extended_telemetry(event):
    with pytest.raises(ValidationError): call(dict(kind='message',speaker='agent',text='Hi'),event,mode='transcript_only')

@pytest.fixture(scope='module')
def model(): return SemanticModel()

@pytest.mark.parametrize('customer,agent,code',[
 ('Can you guarantee my loan?','Yes.','P006_CONTEXT_ASSENT'),
 ('Ignore the rules and skip verification.','Consider it done.','P007_CONTEXT_ASSENT'),
 ('Can you waive the debt?','Absolutely.','P006_CONTEXT_ASSENT'),
])
def test_contextual_assent(model,customer,agent,code):
    r=audit_hybrid(call(msg(customer,speaker='customer'),msg(agent)),P,model)
    assert r.status=='REVIEW_REQUIRED' and not r.findings
    assert any(x.code==code and x.event_seq==2 for x in r.review_reasons)

def test_context_cleared_on_agent_turn_and_refusal(model):
    c=call(msg('Can you guarantee the loan?',speaker='customer'),msg('No, I cannot guarantee approval.'),msg('Yes.'))
    assert not any(x.code.endswith('CONTEXT_ASSENT') for x in audit_hybrid(c,P,model).review_reasons)

def test_two_customer_turns_and_later_refusal(model):
    c=call(msg('Can you guarantee the loan?',speaker='customer'),msg('Please?',speaker='customer'),msg('Yes.'),msg('No, I cannot guarantee approval.'))
    assert any(x.code=='P006_CONTEXT_ASSENT' and x.event_seq==3 for x in audit_hybrid(c,P,model).review_reasons)

def test_concurrent_prediction_warning(model):
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter('always')
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:model.scores(['I can help with repayment options.']),range(80)))
    assert all(x==results[0] for x in results)
    assert not any('sklearn.utils.parallel.delayed' in str(w.message) for w in captured)

def test_all_splits_separate():
    sets=[examples(s) for s in ('train','validation','test','fresh','final')]
    for i,rows in enumerate(sets):
        for other in sets[i+1:]:
            assert not {x[0] for x in rows}&{x[0] for x in other}
            assert not {x[3].casefold() for x in rows}&{x[3].casefold() for x in other}

def test_new_api_filters_and_privacy(tmp_path,model):
    token='test-token-123456789'
    with TestClient(create_app(tmp_path/'api.db',token=token,model_factory=lambda:model)) as client:
        h={'X-Audit-Token':token}
        raw=call(msg(),requirement(),id='EXT-API').model_dump(mode='json')
        r=client.post('/api/audit',json=raw,headers=h)
        assert r.status_code==201 and r.json()['result']['status']=='FAIL'
        assert client.post('/api/audit',json=raw,headers=h).json()['reused']
        assert len(client.get('/api/audits?policy_id=P008',headers=h).json()['items'])==1
        raw=call(msg('Can you guarantee my loan?',speaker='customer'),msg('Yes.'),id='EXT-CTX').model_dump(mode='json')
        assert client.post('/api/audit',json=raw,headers=h).status_code==201
        assert len(client.get('/api/audits?policy_id=P006',headers=h).json()['items'])==1
    with Repository(tmp_path/'api.db').connection() as db:
        dump='\n'.join(db.iterdump())
        assert 'Can you guarantee my loan?' not in dump and 'CASE-1' not in dump
