"""Train the browser encoder with NumPy and compare it with multinomial Naive Bayes."""
from pathlib import Path
import json
import re
from collections import Counter
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D, LIMIT, SEED = 20, 24, 17
rng = np.random.default_rng(SEED)

def read(name):
    pairs = []
    for row in (ROOT / 'research' / name).read_text().splitlines():
        label, phrases = row.split('\t')
        pairs.extend((s, label) for s in phrases.split('|'))
    return pairs

def tokens(s):
    return re.findall('[a-z0-9]+', s.lower())[:LIMIT]

def softmax(x):
    exp = np.exp(x - x.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)

def run():
    train, test = read('corpus.tsv'), read('holdout.tsv')
    labels = sorted(set(y for _, y in train))
    vocab = {w:i+1 for i,w in enumerate(sorted({w for s,_ in train for w in tokens(s)}))}
    shapes = {'E':(len(vocab)+1,D), 'P':(LIMIT,D), 'Q':(D,D), 'K':(D,D),
              'V':(D,D), 'F':(D,32), 'G':(32,D), 'C':(D,len(labels))}
    weights = {k:rng.normal(0,.15,size=s) for k,s in shapes.items()}
    weights['E'][0] = 0
    first = {k:np.zeros_like(v) for k,v in weights.items()}
    second = {k:np.zeros_like(v) for k,v in weights.items()}
    def forward(s):
        ids = [vocab.get(w,0) for w in tokens(s)] or [0]
        x = weights['E'][ids] + weights['P'][:len(ids)]
        q,k,v = [x @ weights[n] for n in 'QKV']
        a = softmax(q @ k.T / np.sqrt(D))
        h = x + a @ v
        r = np.maximum(0,h @ weights['F'])
        pooled = (h + r @ weights['G']).mean(axis=0)
        return softmax(pooled @ weights['C']), (ids,x,q,k,v,a,h,r,pooled)
    step = 0
    for epoch in range(60):
        for i in rng.permutation(len(train)):
            s,label = train[i]
            error, (ids,x,q,k,v,a,h,r,pooled) = forward(s)
            error[labels.index(label)] -= 1
            grad = {'C':np.outer(pooled,error)}
            dh = np.tile(error @ weights['C'].T / len(ids),(len(ids),1))
            grad['G'] = r.T @ dh
            dr = (dh @ weights['G'].T) * (r > 0)
            grad['F'] = h.T @ dr
            dh += dr @ weights['F'].T
            da = dh @ v.T
            ds = a * (da - (da*a).sum(axis=1,keepdims=True)) / np.sqrt(D)
            dx = dh.copy()
            for name, delta in zip('QKV',(ds @ k,ds.T @ q,a.T @ dh)):
                grad[name] = x.T @ delta
                dx += delta @ weights[name].T
            grad['P'] = np.zeros_like(weights['P'])
            grad['P'][:len(ids)] = dx
            grad['E'] = np.zeros_like(weights['E'])
            np.add.at(grad['E'],ids,dx)
            step += 1
            for n,g in grad.items():
                first[n] = .9*first[n]+.1*g
                second[n] = .999*second[n]+.001*g*g
                weights[n] -= .002*(first[n]/(1-.9**step))/(np.sqrt(second[n]/(1-.999**step))+1e-8)
    model = dict(labels=labels,vocab=vocab,limit=LIMIT,weights={k:v.round(8).tolist() for k,v in weights.items()})
    (ROOT/'research/model.json').write_text(json.dumps(model,separators=(',',':')))
    counts = {y:Counter(w for s,c in train if y==c for w in tokens(s)) for y in labels}
    def baseline(s):
        def score(y):
            c = counts[y]
            return sum(np.log((c[w]+1)/(c.total()+len(vocab))) for w in tokens(s) if w in vocab)
        return max(labels,key=score)
    def evaluate(test):
        rows = []
        for s,y in test:
            p,_ = forward(s)
            rows.append(dict(text=s,expected=y,transformer=labels[p.argmax()],baseline=baseline(s),score=float(p.max())))
        stats = {}
        for name in ('baseline','transformer'):
            cm = np.zeros((len(labels),len(labels)),int)
            for row in rows:
                cm[labels.index(row['expected']),labels.index(row[name])]+=1
            stats[name] = dict(correct=int(cm.trace()),total=int(cm.sum()),macro_f1=float(np.mean(2*cm.diagonal()/(cm.sum(0)+cm.sum(1)))),confusion=cm.tolist())
        return rows, stats
    rows,stats = evaluate(test)
    challenge_rows, challenge_stats = evaluate(read("challenge.tsv"))
    result = dict(seed=SEED,training=len(train),parameters=sum(v.size for v in weights.values()),labels=labels,metrics=stats,predictions=rows,challenge_metrics=challenge_stats,challenge_predictions=challenge_rows)
    (ROOT/'research/results.json').write_text(json.dumps(result,indent=2))
    print(stats)

if __name__ == '__main__':
    run()
