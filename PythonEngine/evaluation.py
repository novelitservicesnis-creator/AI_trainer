"""Source-backed relationship questions. Oracle reads syntax and bound symbols, not graph rankings."""
import re
from pathlib import Path
from worker import load,save,send
from collections import defaultdict
import time


def cases(folder):
    sources=load(folder,"Sources")
    files=load(folder,"SourceCode")
    symbols={f+"#"+m["symbol"]:(f,m) for f,d in files.items() for m in d.get("methods",[]) if m.get("symbol") and m.get("implemented")}
    routes=load(folder,"ApiEndpoints")
    pool=defaultdict(list)
    for f,d in files.items():
        if f not in sources:
            continue
        lines=sources[f].splitlines()
        for m in d.get("methods",[]):
            name=m["name"]
            if name==m.get("owner") or not m.get("implemented",True):
                continue
            start=m["line"]
            body="\n".join(lines[start-1:m.get("end",start)])
            for link in sorted(m.get("links",[])):
                if link not in symbols:
                    continue
                other,target=symbols[link]
                dest=target["name"]
                if other==f or dest==target.get("owner") or len(dest)<7 or not re.search(r"\b"+re.escape(dest)+r"\s*\(",body):
                    continue
                pool["call"].append((f"Which method in {Path(f).stem} calls {dest}?",f,name,start,dest))
            if "/Repository/" in f:
                for table in set(re.findall(r"\bDataContext\.(\w+)\b(?!\s*\()",body)):
                    if table in m.get("dbRefs",[]):
                        pool["database"].append((f"Which database set does {Path(f).stem}.{name} access?",f,name,start,table))
            if f.endswith((".ts",".tsx",".js",".jsx")):
                for verb,uri in re.findall(r"""\.(get|post|put|delete|patch)\s*(?:<[^;()]+>)?\s*\(\s*['"\x60](/[\w/-]+)""",body):
                    matched=[e for e in routes if e["verb"].lower()==verb and ("/"+e["route"].lower()).split("{")[0].rstrip("/").endswith(uri.lower().rstrip("/"))]
                    if len(matched)==1 and len(uri.strip("/"))>4:
                        pool["client"].append((f"Which frontend method calls {verb.upper()} {uri}?",f,name,start,matched[0]["name"]))
    out=[]
    for kind,count in (("call",20),("database",15),("client",15)):
        grouped=defaultdict(set)
        for item in pool[kind]:
            grouped[item[0]].add(item)
        items=[next(iter(grouped[q])) for q in sorted(grouped) if len(grouped[q])==1]
        # Spread samples across the sorted candidates for module diversity.
        for i in range(min(count,len(items))):
            q,f,name,line,target=items[i*len(items)//min(count,len(items))]
            out.append(dict(kind=kind,question=q,file=f,method=name,line=line,target=target))
    return out


def benchmark(folder,retrieve):
    results=[]
    questions=cases(folder)
    for i,case in enumerate(questions):
        if i%5==0:
            send(progress=f"Checking relationships {i}/{len(questions)}")
        t=time.perf_counter()
        result=retrieve(case["question"])
        rows=result["evidence"]
        target=case["method"]+":"+str(case["line"])
        def matches(row):
            return row["file"]==case["file"] and target in row["methods"]
        top=rows[0] if rows else {}
        hit=any(matches(r) for r in rows[:4])
        answer=(top.get("database") or [None])[0] if case["kind"]=="database" else (top.get("methods") or [None])[0]
        correct=bool(top and matches(top) and (answer==case["target"] if case["kind"]=="database" else answer==target))
        results.append(dict(**case,hit=hit,correct=correct,prediction=answer,seconds=round(time.perf_counter()-t,4)))
    return results
