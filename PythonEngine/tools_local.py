"""Read-only bounded tools against the published snapshot selected by C#."""
import hashlib
import re
import time
from pathlib import Path
from worker import load
from snapshot import clean
import database

NAMES=("ListFiles","SearchCode","ReadFile","FindReferences","FindMethod",
       "GetMethodImplementation","GetDependencies","GetDatabaseSchema","SearchDatabaseObjects")+database.TOOLS


def read_source(folder,file,cache):
    if file not in cache:
        sources=load(folder,"Sources",{})
        cache.update(sources)
    if file in cache:
        return cache[file]
    # Never allow a path supplied by a caller to enlarge the registered inventory.
    from discovery import excluded,verify_root
    meta=load(folder,"SourceCode",{}).get(file)
    if not meta:
        raise RuntimeError("File is outside approved inventory")
    root=Path(load(folder,"Project")["rootPath"])
    verify_root(root,folder)
    path=root/file
    if path.resolve()!=path or not path.is_relative_to(root) or path.stat().st_nlink>1 or excluded(path):
        raise RuntimeError("Invalid source path")
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta["hash"]:
        raise RuntimeError("Source no longer matches the inventory. Run refresh.")
    cache[file]=clean(raw.decode("utf-8-sig"))
    return cache[file]


def methods(folder,term):
    term=term.casefold()
    for path,item in load(folder,"SourceCode",{}).items():
        for m in item.get("methods",[]):
            if term in m["name"].casefold():
                yield dict(file=path,**m)


def schema_items(data,term):
    for group,items in data.items():
        if not isinstance(items,list):
            continue
        for obj in items:
            if term in str(obj).casefold():
                yield dict(section=group,**obj)


def dispatch(folder,job):
    name=job.get("tool")
    if name not in NAMES:
        raise RuntimeError("Unknown tool. Available: "+", ".join(NAMES))
    q=(job.get("query") or "").strip()
    if len(q)>500:
        raise RuntimeError("Query too long")
    term=q.casefold()
    offset=max(0,min(job.get("offset",0),10_000_000))
    limit=max(1,min(job.get("limit",50),500))
    deadline=time.monotonic()+15
    def check():
        if time.monotonic()>deadline:
            raise RuntimeError("Search time limit reached")
    def items():
        if name in database.TOOLS:
            data=load(folder,"DatabaseLinks",{})
            if not data:
                raise RuntimeError("Refresh project knowledge first")
            obj=database.find(data,q)
            if not obj:
                raise RuntimeError("Specify one known schema-qualified object")
            yield from database.rows(folder,data,obj,name)
        elif name=="ListFiles":
            for path in load(folder,"SourceCode",{}):
                if term in path.casefold():
                    yield path
        elif name=="ReadFile":
            text=read_source(folder,q,{})
            for line,value in enumerate(text.splitlines(),1):
                yield dict(line=line,source=value)
        elif name in ("SearchCode","FindReferences"):
            if not term:
                raise RuntimeError("Search term required")
            match=re.compile(r"\b"+re.escape(q)+r"\b",re.I) if name=="FindReferences" else None
            for file,text in load(folder,"Sources",{}).items():
                check()
                if term not in text.casefold():
                    continue
                for line,value in enumerate(text.splitlines(),1):
                    if (match.search(value) if match else term in value.casefold()):
                        yield dict(file=file,line=line,source=value,match="text")
        elif name in ("FindMethod","GetMethodImplementation"):
            cache={}
            for m in methods(folder,q):
                if name=="GetMethodImplementation":
                    if not m.get("implemented",True):
                        continue
                    lines=read_source(folder,m["file"],cache).splitlines()
                    m["source"]="\n".join(lines[m["line"]-1:m.get("end",m["line"])])
                yield m
        elif name=="GetDependencies":
            graph=load(folder,"Graph",{})
            nodes=graph.get("nodes",{})
            for a,edge,b,confidence in graph.get("edges",[]):
                src=nodes.get(a,a)
                dst=nodes.get(b,b)
                if term in str((src,dst)).casefold():
                    yield dict(source=src,relation=edge,target=dst,confidence=confidence)
        else:
            yield from schema_items(load(folder,"DatabaseSchema",{}),term)
    rows=[]
    budget=1_500_000
    for i,item in enumerate(items()):
        check()
        if i<offset:
            continue
        budget-=len(str(item))
        if len(rows)>=limit or budget<0:
            if not rows:
                raise RuntimeError("Result too large. Use ReadFile with line offsets.")
            return dict(items=rows,nextOffset=i)
        rows.append(item)
    return dict(items=rows,nextOffset=None)


def direct(folder,question):
    """Exhaustive symbol requests and counts must not depend on a vector top-k."""
    start=time.perf_counter()
    sources=None
    refs=[]
    def result(text,tool):
        return dict(answer=text,evidence=refs,diagnostics=dict(tool=tool,attempts=1,context=refs,
                    retrievalSeconds=round(time.perf_counter()-start,3),responseSeconds=0))
    if match:=database.answer(folder,question):
        text,refs,tool=match
        return result(text,tool)
    pattern=r"(?i)\b(?:all|every|list|find)\s+(?:(?:all|the)\s+)?(?:methods?|functions?)\s+(?:that\s+)?(?:contain(?:ing)?|matching|named|with|include|like)\s+[\x60'\x22]?([\w.]+)"
    if match:=re.search(pattern,question):
        rows=list(methods(folder,match[1].rstrip(".")))
        refs.extend(dict(file=m["file"],line=m["line"],name=m["name"],owner=m.get("owner","")) for m in rows
                    if m.get("name")!=m.get("owner"))
        from knowledge import split
        lines=[]
        for m in refs:
            incidental=match[1].rstrip(".").casefold() not in split(m["name"]).casefold()
            lines.append(f"{m['file']}:{m['line']} {m['owner']+'.' if m['owner'] else ''}{m['name']}"+
                         (" (substring crosses words)" if incidental else ""))
        return result(f"{len(lines)} case-insensitive matches including interface declarations, excluding constructors.\n"+"\n".join(lines),"FindMethod")
    if match:=re.search(r"(?i)\b(?:how many|count)\s+(?:\w+\s+){0,3}?(\w+s)\s*(?:exist|are|do|\?|$)",question):
        noun=match[1]
        scope=set(re.findall(r"\w+",question.lower()))-{"how","many","the","count","are","there","exist","do",noun.lower()}
        sources=load(folder,"Sources",{})
        lines=[]
        for file,text in sources.items():
            if not file.endswith(".cs") or (scope and not any(w in file.lower() for w in scope)):
                continue
            for array in re.finditer(r"\b"+re.escape(noun)+r"\s*=\s*new\s*\[\]\s*\{(.*?)\}\s*;",text,re.I|re.S):
                keys=re.findall(r'\b(?:key|name|id)\s*=\s*"([\w .-]+)"',array[1],re.I)
                if keys:
                    number=text.count("\n",0,array.start())+1
                    refs.append(dict(file=file,line=number,values=keys))
                    lines.append(f"{len(keys)} entries in {noun}: {', '.join(keys)} ({file}:{number}).")
        if lines:
            return result("\n".join(lines)+" This counts declared entries, not running instances.","SearchCode")
    if re.search(r"(?i)\b(?:which|what|list|show)\s+(?:source\s+)?files\b",question):
        from knowledge import tokens
        terms=set(tokens(question))-{"which","what","involved","are","show","list","file","source","the","and","used","related","in"}
        matches=[]
        for file,item in load(folder,"SourceCode",{}).items():
            available=set(tokens(Path(file).stem))
            if not available & terms:
                continue
            for m in item.get("methods",[]):
                if not m.get("implemented",True):
                    continue
                body=available|set(tokens(m["name"]+" "+" ".join(m.get("calls",[]))))
                if all(any(w.startswith(t[:5]) for w in body) for t in terms):
                    name=set(tokens(m["name"]))
                    score=sum(any(w.startswith(t[:5]) for w in available) for t in terms)*10
                    score+=len(name & {"send","run","execute","process","start","trigger"})*15
                    score+=len(name & terms)*3+min(6,len(m.get("calls",[])))
                    matches.append((score,file,m))
        graph=load(folder,"Graph",{})
        nodes=graph.get("nodes",{})
        candidates={(file,m["name"],m["line"]) for _,file,m in matches}
        related=set()
        for a,edge,b,_ in graph.get("edges",[]):
            if edge=="calls" and a in nodes and b in nodes and tuple(nodes[a]) in candidates and tuple(nodes[b]) in candidates:
                related.update((tuple(nodes[a]),tuple(nodes[b])))
        seen=set()
        matches=[(score+25*((file,m["name"],m["line"]) in related),file,m) for score,file,m in matches
                 if score>=20 or (file,m["name"],m["line"]) in related]
        for _,file,m in sorted(matches,key=lambda a:-a[0]):
            if file in seen:
                continue
            seen.add(file)
            refs.append(dict(file=file,line=m["line"],name=m["name"]))
        if refs:
            return result("Candidate files by symbol and call matches:\n"+"\n".join(
                f"{r['file']}:{r['line']} {r['name']}" for r in refs),"FindMethod + GetDependencies")
    return None
