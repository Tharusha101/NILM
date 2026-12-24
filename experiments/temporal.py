"""Small trainable temporal convolution on cycle descriptors. Development control only."""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import log_softmax
from threadpoolctl import threadpool_limits

from experiments import benchmark as b
from ml.model_v4 import extract_features, train

FILTERS = 12
BLOCKS = 4
CHANNELS = 6
WIDTH = CHANNELS*3


def inputs(x):
    """One 3-cycle patch per time step. Scale in amperes is fixed, not fitted."""
    cycles = np.asarray(x, dtype=np.float64).reshape(len(x), 60, 80)
    cycles = cycles - cycles.mean(axis=2, keepdims=True)
    h = np.abs(np.fft.rfft(cycles, axis=2))[:,:, [1,3,5,7]]*(2/80)
    descriptors = np.concatenate((np.std(cycles, axis=2, keepdims=True),
                                  abs(cycles).max(axis=2, keepdims=True), h), axis=2)
    z = np.pad(np.log1p(descriptors/.05), ((0,0),(1,1),(0,0)))
    return np.concatenate([z[:,k:k+60] for k in range(3)], axis=2)


def layout(classes):
    return (WIDTH+1)*FILTERS+(BLOCKS*FILTERS+1)*classes


def forward(p, x):
    k = WIDTH*FILTERS
    kernel = p[:k].reshape(WIDTH, FILTERS)
    hidden = np.tanh(x.reshape(-1, WIDTH) @ kernel + p[k:k+FILTERS])
    pooled = hidden.reshape(len(x), BLOCKS, 60//BLOCKS, FILTERS).mean(axis=2).reshape(len(x),-1)
    head = p[k+FILTERS:].reshape(BLOCKS*FILTERS+1,-1)
    return log_softmax(pooled @ head[:-1]+head[-1],axis=1), hidden, pooled, head


def objective(p, x, labels, weights):
    lp, hidden, pooled, head = forward(p,x)
    scale = weights[:,None]/weights.sum()
    reg = 1e-4
    cost = -(scale*labels*lp).sum()+.5*reg*np.dot(p,p)
    delta = (np.exp(lp)-labels)*scale
    dpool = (delta @ head[:-1].T).reshape(len(x),BLOCKS,1,FILTERS)
    dh = ((1-hidden**2).reshape(len(x),BLOCKS,-1,FILTERS)*dpool/(60//BLOCKS)).reshape(-1,FILTERS)
    grad = np.concatenate([(x.reshape(-1,WIDTH).T @ dh).ravel(), dh.sum(axis=0),
                           (pooled.T @ delta).ravel(), delta.sum(axis=0)])
    return cost, grad+reg*p


@threadpool_limits.wrap(limits=1)
def run():
    frame = b.load()
    frame = frame[~frame.local].copy()
    # Index by full public row order, since a TDHA source repeats across starts.
    x, info = extract_features.load_snippets()
    public = np.array([j for j,r in enumerate(info) if r["dataset"] != "LOCAL"])
    if len(public) != 1642:
        raise ValueError("expected 1642 public snippets")
    indices = public[frame.index.to_numpy()//3-26]
    for (index,row), j in zip(frame.iterrows(), indices):
        if index%3 or any(row[key] != info[j][key] for key in ("source","group","label")):
            raise ValueError("snippet manifest differs from frozen table")
    selected = np.ascontiguousarray(x[indices], dtype="<f4")
    patches = inputs(selected)
    frame["offset"] = np.arange(len(frame))
    classes = np.array(b.CLASSES)
    out = {"input_sha256":hashlib.sha256(selected.tobytes()).hexdigest(),
           "seed":b.SEED, "parameters":layout(len(classes)), "runs":[]}
    all_parts = list(b.folds(frame,"public"))+[(frame[frame.known],frame[~frame.known])]
    known = [[],[],[]]
    for k,(fit,test) in enumerate(all_parts):
        if set(fit.group) & set(test.group) or not fit.known.all():
            raise ValueError("split leakage")
        train_x = patches[fit.offset]
        labels = (fit.target.to_numpy()[:,None] == classes).astype(float)
        weights = train.weights(fit.target.to_numpy(),fit.group.to_numpy())
        init = np.random.default_rng(b.SEED).normal(0,.1,layout(len(classes)))
        opt = minimize(objective,init,args=(train_x,labels,weights),method="L-BFGS-B",
                       jac=True,options={"maxiter":80})
        if not np.isfinite(opt.fun) or opt.status not in (0,1):
            raise RuntimeError(str(opt.message))
        start = time.perf_counter_ns()
        proba = np.exp(forward(opt.x,patches[test.offset])[0])
        elapsed = (time.perf_counter_ns()-start)/1e3/len(test)
        out["runs"].append(dict(fold=k, iterations=int(opt.nit), stop=str(opt.message),
                                host_us_per_row=round(elapsed,3)))
        sample = [test.target.to_numpy(),classes[proba.argmax(axis=1)],train.gate(proba)]
        if test.known.all():
            for result, values in zip(known,sample):
                result.extend(values)
        else:
            out["unknown"] = b.metrics(*sample,unknown=True)
    out["public"] = b.metrics(*known)
    return out


if __name__ == "__main__":
    result = json.dumps(run(), indent=2, allow_nan=False)
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        print(result,file=f)
    print(result)
