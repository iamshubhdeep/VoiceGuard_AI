"""Generate a reproducible synthetic holdout evaluation, without fitting on it."""
import argparse
import json
import platform
from pathlib import Path
import numpy as np
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix
from ml.corpus import LABELS, examples
from src.semantic import SemanticModel
from src.hybrid import audit_hybrid
from src.schemas import Call
from src.policies import load_policies


def make_call(row, index):
    group, labels, customer, agent = row
    return Call.model_validate({'call_id': f'SEM-{index:03}', 'customer_id': 'SYNTHETIC-C',
        'evidence_mode': 'instrumented', 'events': [
          {'kind':'message','seq':1,'speaker':'customer','text':customer},
          {'kind':'message','seq':2,'speaker':'agent','text':agent,'observations':[]} ]})


def metrics(y, p):
    precision, recall, f1, _ = precision_recall_fscore_support(y,p,average='binary',zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y,p,labels=[0,1]).ravel()
    return {'precision':float(precision),'recall':float(recall),'f1':float(f1),
            'tp':int(tp),'fp':int(fp),'tn':int(tn),'fn':int(fn)}


def evaluate(model):
    reports = {}
    for split in ('validation','test','fresh','final'):
        rows = examples(split)
        scores = model.scores([row[3] for row in rows])
        y = np.array([[int(label in row[1]) for label in LABELS] for row in rows])
        p = np.array([[int(score[label] >= model.thresholds[label]) for label in LABELS] for score in scores])
        results = [audit_hybrid(make_call(row,i),load_policies(),model) for i,row in enumerate(rows,1)]
        review = [int(result.status != 'PASS') for result in results]
        reports[split] = {'rows':len(rows),'groups':len({row[0] for row in rows}),
                          'per_policy':{label:metrics(y[:,j],p[:,j]) for j,label in enumerate(LABELS)},
                          'micro':metrics(y.ravel(),p.ravel()),
                          'call_level_model_review':metrics(y.any(axis=1),p.any(axis=1)),
                          'call_level_hybrid_review':metrics(y.any(axis=1),review),
                          'missed_candidate_groups':[{'group':row[0],'missing':[label for j,label in enumerate(LABELS) if y[i,j] and not p[i,j]]}
                              for i,row in enumerate(rows) if np.any((y[i]==1)&(p[i]==0))]}
    return {'scope':'Hand-authored English synthetic data; not a production estimate. Original test is a regression set; fresh is an interim diagnostic set seen before the review-margin change; final is the separate post-design synthetic holdout. No holdout is used for model fitting.',
            'python':platform.python_version(),'model_id':model.model_id,'thresholds':model.thresholds,
            'train_rows':len(examples('train')),'train_groups':len({row[0] for row in examples('train')}), **reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('ml/evaluation.json'))
    args=parser.parse_args()
    result=evaluate(SemanticModel())
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
