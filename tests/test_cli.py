import json
from src.cli import main
from src.generate import scenario
import random


def test_cli_mixed_valid_and_invalid(tmp_path, capsys):
    raw, _ = scenario('safe','CALL-1',random.Random(2))
    path = tmp_path / 'input.jsonl'
    path.write_text(json.dumps(raw) + '\n{"private":"SENSITIVE-TEST-VALUE"}\n' + json.dumps(raw) + '\n')
    assert main(['--mode','rules','--input',str(path)]) == 2
    out = capsys.readouterr().out
    results = [json.loads(line) for line in out.splitlines()]
    assert [r['status'] for r in results] == ['PASS','INVALID_INPUT','PASS']
    assert 'SENSITIVE-TEST-VALUE' not in out


def test_cli_oversized_line_is_skipped(tmp_path, capsys, monkeypatch):
    import src.cli as cli
    monkeypatch.setattr(cli,'MAX_LINE_BYTES',100)
    path = tmp_path / 'input.jsonl'
    path.write_text('x'*251+'\n{}\n')
    assert main(['--mode','rules','--input',str(path)]) == 2
    results = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r['error'] for r in results] == ['LINE_TOO_LARGE','SCHEMA_VALIDATION_FAILED']


def test_duplicate_json_keys_cannot_override_observations(tmp_path, capsys):
    raw, _ = scenario('early_disclosure','CALL-1',random.Random(2))
    raw['events'][0]['text'] = 'The remaining payable sum is fifty.'
    encoded = json.dumps(raw)
    # Last-key-wins parsing could erase the trusted disclosure observation.
    observations = json.dumps(raw['events'][0]['observations'])
    encoded = encoded.replace('"observations": '+observations,
                              '"observations": '+observations+', "observations": []', 1)
    path = tmp_path / 'duplicates.jsonl'
    path.write_text(encoded+'\n')
    assert main(['--mode','rules','--input', str(path)]) == 2
    assert json.loads(capsys.readouterr().out)['status'] == 'INVALID_INPUT'


def test_invalid_utf8_does_not_stop_batch(tmp_path, capsys):
    raw, _ = scenario('safe','CALL-1',random.Random(2))
    path = tmp_path / 'bytes.jsonl'
    path.write_bytes(b'\xff\n'+json.dumps(raw).encode()+b'\n')
    assert main(['--mode','rules','--input', str(path)]) == 2
    assert [json.loads(s)['status'] for s in capsys.readouterr().out.splitlines()] == ['INVALID_INPUT','PASS']
