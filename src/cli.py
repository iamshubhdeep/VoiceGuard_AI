"""Read JSONL, emit one JSON result per line; invalid data is never passed."""
import argparse
import json
import sys
from pathlib import Path
from pydantic import ValidationError
from src.schemas import Call
from src.policies import load_policies
from src.engine import audit_call

MAX_LINE_BYTES = 2_000_000


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate JSON key')
        obj[key] = value
    return obj


def _reject_constant(_value):
    raise ValueError('non-standard JSON constant')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--mode', choices=['hybrid', 'rules'], default='hybrid',
                        help='rules covers seven structured-event policies; hybrid adds local semantic review')
    args = parser.parse_args(argv)
    policies = load_policies()
    model = None
    if args.mode == 'hybrid':
        from src.hybrid import audit_hybrid
        from src.semantic import SemanticModel
        try:
            model = SemanticModel()
        except Exception:
            print('Semantic model initialization failed; hybrid audits will require review.', file=sys.stderr)
    rejected = False
    with args.input.open('rb') as source:
        index = 0
        while True:
            raw = source.readline(MAX_LINE_BYTES + 1)
            if not raw:
                break
            index += 1
            if len(raw) > MAX_LINE_BYTES:
                while raw and not raw.endswith(b'\n'):
                    raw = source.readline(MAX_LINE_BYTES + 1)
                print(json.dumps({'line': index, 'status': 'INVALID_INPUT', 'error': 'LINE_TOO_LARGE'}))
                rejected = True
                continue
            try:
                parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object,
                                    parse_constant=_reject_constant)
                call = Call.model_validate(parsed)
                result = audit_hybrid(call, policies, model) if args.mode == 'hybrid' else audit_call(call, policies)
                print(result.model_dump_json())
            except (ValidationError, ValueError, RecursionError):
                # Do not print exception inputs, which may contain sensitive data.
                print(json.dumps({'line': index, 'status': 'INVALID_INPUT', 'error': 'SCHEMA_VALIDATION_FAILED'}))
                rejected = True
    return 2 if rejected else 0


if __name__ == '__main__':
    sys.exit(main())
