"""Pure-Python inference for the student-scale supervised learning experiment."""
from functools import lru_cache
from pathlib import Path
import json
import math
import re

@lru_cache(maxsize=1)
def model():
    return json.loads((Path(__file__).resolve().parents[1]/'research/model.json').read_text())

def project(row,matrix):
    return [sum(a*b for a,b in zip(row,col)) for col in zip(*matrix)]

def plus(row,other):
    return [x+y for x,y in zip(row,other)]

def softmax(row):
    top=max(row);exps=[math.exp(x-top) for x in row];total=sum(exps)
    return [x/total for x in exps]

def classify(text):
    m=model();weights=m['weights']
    words=re.findall('[a-z0-9]+',text.lower())[:m['limit']]
    ids=[m['vocab'].get(w,0) for w in words] or [0]
    x=[plus(weights['E'][v],weights['P'][i]) for i,v in enumerate(ids)]
    keys=[project(v,weights['K']) for v in x];values=[project(v,weights['V']) for v in x]
    outputs=[]
    for v in x:
        q=project(v,weights['Q'])
        attention=softmax([sum(a*b for a,b in zip(q,k))/math.sqrt(len(q)) for k in keys])
        h=plus(v,project(attention,values))
        outputs.append(plus(h,project([max(0,z) for z in project(h,weights['F'])],weights['G'])))
    pooled=[sum(col)/len(x) for col in zip(*outputs)]
    scores=softmax(project(pooled,weights['C']));idx=scores.index(max(scores))
    return m['labels'][idx],scores[idx]
