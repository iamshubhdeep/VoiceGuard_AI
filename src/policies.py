"""Policy metadata is versioned; the seven safety predicates are code-owned."""
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from src.schemas import StrictModel, PolicyId

DEFAULT_PATH = Path(__file__).resolve().parents[1] / 'config' / 'policies.json'

class Policy(StrictModel):
    id: PolicyId
    name: str = Field(min_length=1)
    severity: Literal['CRITICAL', 'HIGH', 'MEDIUM']

class PolicySet(StrictModel):
    version: str = Field(pattern=r'^\d+\.\d+\.\d+$')
    policies: list[Policy]

    @model_validator(mode='after')
    def validate_required(self):
        if len(self.policies) != 7 or {p.id for p in self.policies} != {'P001','P002','P003','P004','P008','P009','P010'}:
            raise ValueError('all seven deterministic policies must be present exactly once')
        if any(p.severity != ('CRITICAL' if p.id in {'P001','P002','P003','P004'} else 'MEDIUM' if p.id == 'P010' else 'HIGH') for p in self.policies):
            raise ValueError('invalid policy severity')
        return self


def load_policies(path: Path = DEFAULT_PATH) -> PolicySet:
    return PolicySet.model_validate_json(path.read_text(encoding='utf-8'))
