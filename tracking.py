"""Check adjacent OpenXR-style position records before comparing coordinates."""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import re
import sys

TOKEN=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}")
MAX_TICK=2**63-1
MAX_ITEMS=20000
MAX_BYTES=6_000_000
MAX_POSITION=10**9


def check(ok, at, reason):
    if not ok:
        raise ValueError(f"{at}: {reason}")


def shape(x, keys, at):
    check(type(x) is dict and set(x)==set(keys),at,"unexpected or missing fields")


def label(x, at):
    check(type(x) is str and TOKEN.fullmatch(x),at,"expected opaque identifier")
    return x


def int_between(x, low, high, at):
    check(type(x) is int and low<=x<=high,at,f"expected integer from {low} to {high}")
    return x


def array(x, at):
    check(type(x) is list and len(x)<=MAX_ITEMS,at,"invalid array size")
    return x


def evaluate(doc):
    shape(doc,{"session","space","max_gap_ticks","threshold_mm","change_history","changes","samples"},"$")
    session=label(doc["session"],"session")
    space=label(doc["space"],"space")
    gap=int_between(doc["max_gap_ticks"],1,MAX_TICK,"max_gap_ticks")
    threshold=int_between(doc["threshold_mm"],0,MAX_POSITION,"threshold_mm")
    history=doc["change_history"]
    check(type(history) is str and history in {"complete","unknown"},"change_history","invalid coverage")
    relevant_missing=False
    changes=set()
    seen=set()
    for index,row in enumerate(array(doc["changes"],"changes")):
        at=f"changes[{index}]"
        shape(row,{"session","space","tick"},at)
        identity=(label(row["session"],at),label(row["space"],at))
        tick=row["tick"]
        if tick is not None:
            tick=int_between(tick,0,MAX_TICK,at)
        event=(*identity,tick)
        check(event not in seen,at,"duplicate reference-space event")
        seen.add(event)
        if identity==(session,space):
            if tick is None:
                relevant_missing=True
            else:
                changes.add(tick)
    ordered=sorted(changes)
    missing=["reference_change"] if history!="complete" or relevant_missing else []
    previous=None
    statuses=[]
    pairs=[]
    for index,row in enumerate(array(doc["samples"],"samples")):
        at=f"samples[{index}]"
        shape(row,{"tick","valid","tracked","position_mm"},at)
        tick=int_between(row["tick"],0,MAX_TICK,at)
        valid,tracked=row["valid"],row["tracked"]
        check(type(valid) is bool and type(tracked) is bool and (valid or not tracked),at,"invalid component flags")
        point=row["position_mm"]
        if point is not None:
            check(type(point) is list and len(point)==3,at,"expected three integer position coordinates")
            for item in point:
                int_between(item,-MAX_POSITION,MAX_POSITION,at)
        check(not valid or point is not None,at,"valid position requires coordinates")
        state="tracked" if tracked else ("valid_untracked" if valid else "invalid")
        interval=bisect_right(ordered,tick)
        statuses.append({"sample":index+1,"state":state,"interval":None if missing else interval})
        if previous is not None:
            old_tick,old_point,old_state,old_interval=previous
            check(tick>old_tick,at,"sample ticks must strictly increase")
            reasons=[]
            if old_state!="tracked" or state!="tracked":
                reasons.append("untracked_or_invalid_sample")
            if tick-old_tick>gap:
                reasons.append("sampling_gap")
            if missing:
                reasons.append("reference_history_unknown")
            elif old_interval!=interval:
                reasons.append("crosses_reference_change")
            movement=None
            if not reasons:
                distance_squared=sum((x-y)**2 for x,y in zip(point,old_point))
                movement=distance_squared>threshold**2
            pairs.append({"sample_from":index,"sample_to":index+1,"withheld_reasons":reasons,
                          "above_threshold":movement})
        previous=tick,point,state,interval
    check(bool(statuses),"samples","require at least one sample")
    counts=Counter(s["state"] for s in statuses)
    compared=sum(pair["above_threshold"] is not None for pair in pairs)
    return {"status":"REVIEW" if missing else ("CHECKED" if compared else "NO_COMPARABLE_PAIR"),
            "missing_evidence":missing,"samples":statuses,"pairs":pairs,"counts":dict(sorted(counts.items())),
            "compared_pairs":compared,"above_threshold_pairs":sum(x["above_threshold"] is True for x in pairs)}


def pairs_hook(items):
    d={}
    for key,val in items:
        check(key not in d,"$","duplicate JSON field")
        d[key]=val
    return d


def constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",help="normalized capture JSON, or - for stdin")
    args=parser.parse_args(argv)
    try:
        if args.input=="-":
            data=sys.stdin.buffer.read(MAX_BYTES+1)
        else:
            with Path(args.input).open("rb") as stream:
                data=stream.read(MAX_BYTES+1)
        check(len(data)<=MAX_BYTES,"$","input too large")
        report=evaluate(json.loads(data.decode("utf-8"),object_pairs_hook=pairs_hook,parse_constant=constant))
    except (OSError, ValueError, RecursionError) as error:
        print(f"tracking-interval-check: {error}",file=sys.stderr)
        return 2
    print(json.dumps(report,sort_keys=True,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
