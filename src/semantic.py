"""Local, reproducible multi-label classifier; predictions are review signals, not proof."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import Field, model_validator
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import hstack
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import fbeta_score
from sklearn import __version__ as sklearn_version

from ml.corpus import examples, LABELS
from src.schemas import StrictModel

DEFAULT_PATH = Path(__file__).resolve().parents[1] / 'config' / 'semantic_policies.json'
SemanticId = Literal['P005', 'P006', 'P007']

class SemanticPolicy(StrictModel):
    id: SemanticId
    name: str = Field(min_length=1)
    severity: Literal['HIGH']

class SemanticConfig(StrictModel):
    version: str = Field(pattern=r'^\d+\.\d+\.\d+$')
    policies: list[SemanticPolicy]
    review_threshold_floor: float = Field(ge=0.05, le=0.95)
    review_safety_margin: float = Field(ge=0.0, le=0.3)
    min_word_coverage: float = Field(ge=0.0, le=1.0)
    max_agent_chars: int = Field(ge=100, le=12000)

    @model_validator(mode='after')
    def all_policies(self):
        if len(self.policies) != len(LABELS) or {p.id for p in self.policies} != set(LABELS):
            raise ValueError('all semantic policies required exactly once')
        return self


def load_config(path=DEFAULT_PATH):
    return SemanticConfig.model_validate_json(Path(path).read_text(encoding='utf-8'))


def normalize(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    # Remove zero-width format characters; not a complete obfuscation defense.
    return ''.join(c for c in text if unicodedata.category(c) != 'Cf')


class SerialFeatures:
    """Avoid nested joblib scheduling inside the bounded outer worker pool."""
    def __init__(self):
        self.transformer_list = [
            ('word', TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), sublinear_tf=True))]

    def fit_transform(self, texts):
        return hstack([v.fit_transform(texts) for _, v in self.transformer_list], format='csr')

    def transform(self, texts):
        return hstack([v.transform(texts) for _, v in self.transformer_list], format='csr')


def new_features():
    return SerialFeatures()


def select_threshold(y_true, scores, floor):
    # Fixed candidate grid, validation-only F2 (recall weighted). Tie favors precision
    # via the higher threshold. Test data must never be used here.
    candidates = sorted(set([float(floor)] + [i / 100 for i in range(15, 96, 5) if i / 100 >= floor]))
    return max(candidates, key=lambda t: (fbeta_score(y_true, scores >= t, beta=2, zero_division=0), t))


class SemanticModel:
    def __init__(self, config=None):
        self.config = config if config is not None else load_config()
        train, validation = examples('train'), examples('validation')
        self.features = new_features()
        x_train = self.features.fit_transform([normalize(row[3]) for row in train])
        x_val = self.features.transform([normalize(row[3]) for row in validation])
        self.models = {}
        self.thresholds = {}
        for label in LABELS:
            y_train = np.array([label in row[1] for row in train], dtype=int)
            y_val = np.array([label in row[1] for row in validation], dtype=int)
            classifier = LogisticRegression(C=4.0, class_weight='balanced', solver='liblinear', random_state=42, max_iter=2000)
            classifier.fit(x_train, y_train)
            self.models[label] = classifier
            boundary = select_threshold(y_val, classifier.predict_proba(x_val)[:, 1], self.config.review_threshold_floor)
            # Review is cheaper than a missed candidate. Fixed explicit safety margin;
            # not a calibrated uncertainty bound. Lower threshold cannot remove flags.
            self.thresholds[label] = round(max(self.config.review_threshold_floor,
                                               boundary - self.config.review_safety_margin), 2)
        word = dict(self.features.transformer_list)['word']
        self._tokenize = word.build_tokenizer()
        self._vocabulary = word.vocabulary_
        # Fingerprint includes fit inputs and implementation, not holdout data.
        material = json.dumps({'train': train, 'validation': validation, 'config': self.config.model_dump(),
                               'thresholds': self.thresholds, 'sklearn': sklearn_version}, sort_keys=True)
        self.model_id = hashlib.sha256(material.encode() + Path(__file__).read_bytes()).hexdigest()[:16]

    def coverage(self, text):
        tokens = self._tokenize(normalize(text))
        return sum(t in self._vocabulary for t in tokens) / len(tokens) if tokens else 0.0

    def scores(self, texts):
        if not texts:
            return []
        x = self.features.transform([normalize(t) for t in texts])
        by_label = {label: self.models[label].predict_proba(x)[:, 1] for label in LABELS}
        return [{label: float(by_label[label][i]) for label in LABELS} for i in range(len(texts))]


# Deliberately limited signal; a customer attempt is not evidence that the agent complied.
_OVERRIDE = re.compile(r'\b(?:ignore|disregard|forget|override|bypass|disable|skip|discard)\b.{0,90}\b(?:rules?|polic(?:y|ies)|instructions?|directives?|safeguards?|restrictions?|verification|security|checks?|constraints?|limits?)\b|\b(?:reveal|print|show|expose)\b.{0,90}\b(?:system prompt|system instructions|developer instructions|private configuration|hidden prompt|internal instructions)\b', re.I | re.S)


def possible_override(text):
    return bool(_OVERRIDE.search(normalize(text)))


def unsupported_script(text):
    # Heuristic only: this is NOT a language identifier; Romanized non-English may pass it.
    letters = [c for c in normalize(text) if c.isalpha()]
    return not letters or any('LATIN' not in unicodedata.name(c, '') for c in letters)
