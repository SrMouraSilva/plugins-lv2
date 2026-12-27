#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Can the detector for one note at a time find the lowest note of a chord, if it only hears what is under the top of the range?

    python3 tools/midi-test/lowest_in_chords.py

Against the network with "Lowest note only", on chords made of notes recorded alone (a low one and 1 to 4 above C3) and on the
accompaniments of GuitarSet, player 05. The result is in RESEARCH.md, 4.9.
"""
import json
from multiprocessing import Pool

import numpy as np
from scipy import signal as sp

import data
import evaluate
import single
import study

R=48000; hz=lambda p:440*2**((p-69)/12)
RNG={"E2-A2":(40,45),"E2-B2":(40,47),"E2-E3":(40,52)}
def lim(audio,hi,order): return sp.sosfilt(sp.butter(order,hz(hi+.8),fs=R,output="sos"),audio).astype(np.float32)
def track(notes,lo,hi,n):
    out=np.zeros(n,int)
    for a,b,p in sorted(notes,key=lambda x:-x[2]):
        p=int(round(p))
        if lo<=p<=hi: out[max(0,int(np.ceil(a*200))):max(0,int(np.ceil(b*200)))]=p
    return out
def systems(audio,net,lo,hi):
    out={"network, lowest only":net,"one note, as it is":single.notes_of(audio)}
    for o in (4,8): out[f"one note, cut of order {o}"]=single.notes_of(lim(audio,hi,o))
    return out
def judge(ref_notes,audio,net):
    res={}
    n=int(len(audio)/R*200)
    for name,(lo,hi) in RNG.items():
        ref=track(ref_notes,lo,hi,n)
        # notes of the range that are its lowest when they start
        st=[(a,b,int(round(p))) for a,b,p in ref_notes if lo<=round(p)<=hi and b-a>.1 and int((a+.03)*200)<n and ref[int((a+.03)*200)]==round(p)]
        for s,notes in systems(audio,net,lo,hi).items():
            t=track(notes,lo,hi,n); lat=[]
            for a,b,p in st:
                w=np.nonzero(t[int(a*200):int((a+.2)*200)]==p)[0]; lat.append(w[0]*5. if len(w) else None)
            c=res[(name,s)]=dict(right=int(((t==ref)&(ref>0)).sum()),ref=int((ref>0).sum()),said=int((t>0).sum()),lat=lat)
    return res
def job(j):
    kind,k=j
    if kind=="real":
        take=[t for t in data.guitarset(("05",)) if t.name.endswith("comp")][k]; set_=json.loads((evaluate.RESULTS/"settings.json").read_text())["net-d2"]
        audio=take.audio(); return kind,judge(take.notes,audio,evaluate.decode(set_,*evaluate.load("net-d2",take)))
    rnd=np.random.default_rng(k); size=2+k%4; audio=np.zeros(int(1.5*R),np.float32); notes=[]
    pool=sorted(study.state()[0]); low=int(rnd.integers(40,46)); hi=[p for p in pool if 48<=p<=low+26]
    for i,p in enumerate([low,*sorted(int(x) for x in rnd.choice(hi,size-1,replace=False))]):
        x=study.piece(rnd,p); s=.2+.008*i; study.put(audio,int(s*R),x); notes.append((s,min(s+len(x)/R-.05,1.45),p))
    return kind,judge(notes,audio,study.heard(audio)[0])
if __name__=="__main__":
    with Pool(4) as p: rs=p.map(job,[("real",i) for i in range(30)]+[("mix",i) for i in range(80)],2)
    for kind in ("mix","real"):
        print({"mix":"chords made of single notes","real":"real playing"}[kind])
        for key in rs[0][1]:
            r=[x[key] for k,x in rs if k==kind]; lat=[l for x in r for l in x["lat"]]; ok=[l for l in lat if l is not None]
            print("  %-6s %-24s right share of the time %3.0f%%  of what it said, right %3.0f%%  found in 200 ms %3.0f%% of %d, median %3.0f ms, 90%% %3.0f"%(*key,100*sum(x["right"] for x in r)/sum(x["ref"] for x in r),100*sum(x["right"] for x in r)/max(1,sum(x["said"] for x in r)),100*len(ok)/len(lat),len(lat),np.median(ok),np.percentile(ok,90)))
