"""Persistent source sites and project-local call, request and data edges."""
from collections import defaultdict, deque
from pathlib import Path
import re
import time
from worker import load,save

VERSION=2
HTTP=re.compile(r"""\b\w+\.(get|post|put|delete|patch)\s*(?:<[^;()]*>)?\s*\(\s*(?:['"\x60]([^'"\x60?\n]*)|([\w$]+\.\w+))""",re.I)
CALL=re.compile(r"\b(?:(\w+)\s*\.\s*)?(\w+)\s*(?:<[^;\n()]+>)?\s*\(")
SETS=re.compile(r"\b(?:DataContext|_?dbContext|_?db|_?context|_?entities)\.(\w+)\b(?!\s*\()",re.I)


def normalize(route):
    return re.sub(r"\$?\{[^}]+\}", "{}",route.split("?")[0]).strip("/").casefold()


def location(path,method):
    return f"{path}#method{method}"


def extract(path,item,text):
    """Per-file facts. Store only identifiers and source coordinates."""
    client=path.lower().endswith((".ts",".js",".tsx",".jsx",".mjs"))
    methods=item.get("methods",[])
    result=dict(hash=item["hash"],sites=[],requests=[],sets=[],types=[])
    if not methods:
        return result
    lines=text.splitlines()
    constants={}
    imports={}
    if client:
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*\{(.*?)\n\}",text,re.S):
            for name,value in re.findall(r"""(\w+)\s*:\s*['"](/[^'"]*)['"]""",m[2]):
                constants[m[1]+"."+name]=value
        for name,module in re.findall(r"""import\s+(\w+)[^;\n]*?\bfrom\s*['"]([^'"]+)['"]""",text):
            imports[name]=Path(module).stem
    for i,m in enumerate(methods):
        if not m.get("implemented",True):
            continue
        first=m["line"]
        end=m.get("end",first)
        body="\n".join(lines[first-1:end])
        if client:
            for match in HTTP.finditer(body):
                route=match[2] or constants.get(match[3],"")
                if route.startswith("/"):
                    result["requests"].append([i,first+body.count("\n",0,match.start()),match[1].upper(),normalize(route)])
        known=set(c.split(".")[-1] for c in m.get("calls",[]))
        for number in range(first,min(len(lines),end)+1):
            line=lines[number-1]
            if line.lstrip().startswith(("//","/*","*","#")):
                continue
            if client and any(j!=i and n["line"]>first and n["line"]<=number<=n.get("end",n["line"])
                              for j,n in enumerate(methods)):
                continue
            for qualifier,callee in CALL.findall(line):
                if (callee==m["name"] and not qualifier) or (not client and callee not in known):
                    continue
                if client and not qualifier and callee not in {x["name"] for x in methods}:
                    continue
                result["sites"].append([i,number,callee,imports.get(qualifier,qualifier)])
            for table in SETS.findall(line):
                if table in m.get("dbRefs",[]):
                    result["sets"].append([i,number,table])
        for parameter in m.get("parameters",[]):
            if isinstance(parameter,str) and parameter:
                result["types"].append([i,parameter.split()[0]])
    return result


def build(folder,previous,source,docs,edges,links,endpoints):
    old=load(previous,"Relationships",{})
    cached=old.get("files",{}) if old.get("version") in (1,VERSION) else {}
    texts=load(folder,"Sources")
    files={}
    updated=0
    for path,item in source.items():
        if cached.get(path,{}).get("hash")==item["hash"] and not (
                old.get("version")==1 and any(m["name"] in
                {v.split(".")[-1] for v in m.get("calls",[])} for m in item.get("methods",[]))):
            files[path]=cached[path]
        else:
            files[path]=extract(path,item,texts.get(path,""))
            updated+=1
    routes=defaultdict(list)
    types=defaultdict(list)
    names=defaultdict(list)
    by_file=defaultdict(list)
    for key,d in docs.items():
        if d["kind"]=="method":
            names[d["meta"]["name"]].append(key)
            by_file[d["file"],d["meta"]["name"]].append(key)
        elif d["kind"]=="class":
            types[d["meta"]["name"]].append(key)
    for endpoint in endpoints:
        for key in by_file[endpoint["file"],endpoint["name"]]:
            m=docs[key]["meta"]
            if m["line"]<=endpoint["line"]<=m.get("end",m["line"]):
                route=normalize(endpoint["route"])
                if route:
                    routes[endpoint["verb"].upper(),route].append(key)
    data=set()
    def add(a,kind,b,line,proof):
        data.add((a,kind,b,line,proof))
    for path,facts in files.items():
        for i,line,name,qualifier in facts["sites"]:
            key=location(path,i)
            m=docs[key]["meta"]
            candidates=[b for b in edges.get(key,()) if docs[b]["meta"]["name"]==name]
            if not candidates:
                options=[b for b in names[name] if docs[b]["meta"].get("implemented",True)]
                scoped=[b for b in options if (qualifier and
                        Path(docs[b]["file"]).stem.casefold()==qualifier.casefold()) or
                        (not qualifier and docs[b]["file"]==path)]
                candidates=scoped or (options if len(options)==1 and len(name)>6 else [])
            for b in candidates:
                target=docs[b]
                identity=target["file"]+"#"+target["meta"].get("symbol","")
                proof="inferred"
                if identity in m.get("links",[]):
                    proof="roslyn"
                add(key,"calls",b,line,proof)
        for i,line,verb,uri in facts["requests"]:
            for (v,route),targets in routes.items():
                if v!=verb:
                    continue
                lhs=route.removeprefix("api/").rstrip("/")
                rhs=uri.removeprefix("api/").rstrip("/")
                if lhs==rhs or lhs.rstrip("/") == rhs+"/{}" or lhs+"/{}"==rhs:
                    for target in targets:
                        add(location(path,i),"requests",target,line,"route")
        for i,line,table in facts["sets"]:
            add(location(path,i),"database",table,line,"source")
        for i,name in facts["types"]:
            if len(types[name])==1:
                add(location(path,i),"parameter",types[name][0],docs[location(path,i)]["meta"]["line"],"source")
    for name,keys in types.items():
        for k in keys:
            t=docs[k]["meta"]
            for parent in t.get("bases") or []:
                matches=types.get(parent.split("<")[0].split(".")[-1],[])
                if len(matches)==1:
                    add(k,"inherits/implements",matches[0],t["line"],"source")
    for key,d in docs.items():
        if d["kind"]!="method":
            continue
        for owner in types[d["owner"]]:
            if docs[owner]["file"]==d["file"]:
                add(owner,"declares",key,d["meta"]["line"],"source")
        for site in d["meta"].get("sites",[]):
            for dest in edges.get(key,()):
                identity=docs[dest]["file"]+"#"+docs[dest]["meta"].get("symbol","")
                if site["symbol"]==identity:
                    add(key,"calls",dest,site["line"],"roslyn")
    legacy={(a,r,b) for a,r,b,_ in links}
    for a,r,b,_,proof in sorted(data):
        if (a,r,b) not in legacy:
            legacy.add((a,r,b))
            links.append([a,r,b,"confirmed" if proof in ("roslyn","source") else "inferred"])
    summary=dict(version=VERSION,updated=updated,reused=len(files)-updated,removed=len(cached.keys()-files.keys()),
                 sites=len(data),requests=sum(row[1]=="requests" for row in data))
    save(folder,"Relationships",dict(version=VERSION,files=files,sites=sorted(data),summary=summary))
    return summary


class Relationships:
    def __init__(self,folder,docs,texts):
        self.docs=docs
        self.texts=texts
        self.lines={path:text.splitlines() for path,text in texts.items()}
        self.out=defaultdict(list)
        self.back=defaultdict(list)
        self.methods=defaultdict(list)
        for key,d in docs.items():
            if d["kind"]=="method":
                self.methods[d["meta"]["name"].casefold()].append(key)
        for a,kind,b,line,proof in load(folder,"Relationships",{}).get("sites",[]):
            if a not in docs or (b not in docs and kind!="database"):
                continue
            if kind not in ("calls","requests","database"):
                continue
            self.out[a].append((kind,b,line,proof))
            self.back[b].append((kind,a,line,proof))
        self.verbs=defaultdict(set)
        for e in load(folder,"ApiEndpoints",[]):
            for k in self.methods[e["name"].casefold()]:
                if docs[k]["file"]==e["file"]:
                    self.verbs[k].add(e["verb"].upper())
        for rows in self.out.values():
            rows.sort(key=lambda x:x[2])

    def verified(self,key):
        d=self.docs[key]
        m=d["meta"]
        lines=self.lines.get(d["file"],[])
        start=m["line"]-1
        if not (0<=start<len(lines)):
            return False
        if d["kind"] not in ("method","class"):
            return True
        return bool(re.search(r"\b"+re.escape(m["name"])+r"\b",
                              "\n".join(lines[start:min(m.get("end",start+1),start+20)])))

    def exact(self,q):
        words=set(re.findall(r"\w+",q.casefold()))
        method_keys=[k for word in sorted(words) for k in self.methods.get(word,[]) if len(word)>2]
        def owner(k):
            return Path(self.docs[k]["file"]).stem.casefold() in words
        results=[]
        if words & {"database","table","tables","dbset","set","entity","entities"}:
            for k in method_keys:
                if not any(owner(j) for j in method_keys) or owner(k):
                    for kind,b,line,proof in self.out[k]:
                        if kind=="database" and re.search(r"\."+re.escape(b)+r"\b",self.lines[self.docs[k]["file"]][line-1]):
                            results.append((k,line,"references database set "+b))
        route=re.search(r"\b(GET|POST|DELETE|PATCH|PUT)\s+/([^\s?]+)",q,re.I)
        if not route and words & {"calls","callers","caller","invokes","uses","calling","references"}:
            for k in method_keys:
                for kind,src,line,proof in self.back[k]:
                    if kind=="calls":
                        results.append((src,line,proof+" call to "+self.docs[k]["meta"]["name"]))
            if any(owner(x[0]) for x in results):
                results=[x for x in results if owner(x[0])]
        if route and words & {"frontend","react","client","calls","invokes"}:
            uri=normalize(route[2]).removeprefix("api/")
            for k,relations in self.out.items():
                for kind,b,line,proof in relations:
                    if kind!="requests":
                        continue
                    for e in self.docs[b]["routes"]:
                        if normalize(e).removeprefix("api/").removesuffix("/{}")==uri.removesuffix("/{}") and route[1].upper() in self.verbs.get(b,()):
                            results.append((k,line,"route match to "+self.ref(b)))
        return sorted(dict.fromkeys(r for r in results if self.verified(r[0]) and
                      self.docs[r[0]]["meta"]["line"]<=r[1]<=self.docs[r[0]]["meta"].get("end",0)),
                      key=lambda r:(not r[2].startswith("roslyn"),r[0],r[1]))[:20]

    def lookup(self,q):
        """Answer explicit structural requests without a second similarity search."""
        if re.search(r"(?i)\b(flow|workflow|pipeline|engine|sequence|trace|end.to.end)\b",q):
            return None
        start=time.perf_counter()
        found=self.exact(q)
        if not found:
            return None
        rows=[]
        context=[]
        facts=[]
        for k,line,why in found:
            d=self.docs[k]
            m=d["meta"]
            facts.append(f"{self.ref(k)} — line {line}: {why}")
            rows.append(dict(file=d["file"],kind=d["kind"],methods=[f"{m['name']}:{m['line']}"],
                database=[v for kind,v,n,_ in self.out[k] if n==line and kind=="database"],
                routes=d["routes"],line=line,relation=why))
            context.append(f"{d['file']}:{line} "+self.lines[d["file"]][line-1][:300])
        return dict(evidence=rows,diagnostics=dict(verifiedMatches=facts,attempts=1,trace=facts,
            context="\n".join(context),workflow=[],tool="relationship lookup",
            retrievalSeconds=round(time.perf_counter()-start,5)))

    def ref(self,k):
        d=self.docs[k]
        return f"{d['file']}:{d['meta']['line']} {d['meta']['name']}"

    def explore(self,seeds,terms,limit=10):
        seen=set(seeds)
        queue=deque((k,0) for k in seeds)
        found=[]
        while queue and len(found)<limit:
            key,depth=queue.popleft()
            if depth>=3:
                continue
            for reverse,rows in ((False,self.out[key]),(True,self.back[key])):
                for kind,b,line,proof in rows:
                    if b in seen or b not in self.docs or kind=="database":
                        continue
                    d=self.docs[b]
                    label=(d["owner"]+" "+d["meta"]["name"]).casefold()
                    if kind!="requests" and not any(t in label for t in terms) and (reverse or depth>0):
                        continue
                    if not self.verified(b):
                        continue
                    seen.add(b)
                    found.append((b,key,kind,line,reverse,proof))
                    queue.append((b,depth+1))
                    if len(found)>=limit:
                        break
                if len(found)>=limit:
                    break
        return found


    def workflow(self,q,seeds,terms):
        """Follow the selected entry points and derive ordered facts from their own bodies."""
        if not re.search(r"(?i)\b(flow|workflow|pipeline|engine|sequence|trace|end.to.end)\b",q):
            return []
        from knowledge import sanitized
        queue=[]
        for key in seeds:
            if self.docs[key]["kind"]!="method":
                continue
            for kind,client,line,_ in self.back[key]:
                if kind=="requests" and self.verified(client):
                    callers=[src for r,src,_,_ in self.back[client] if r=="calls" and self.verified(src)]
                    queue.extend(callers[:1]+[client])
            queue.append(key)
            for kind,b,_,_ in self.out[key]:
                if b not in self.docs or kind!="calls" or not self.verified(b):
                    continue
                d=self.docs[b]
                if d["file"]==self.docs[key]["file"] and re.match(
                        r"^(Apply|Process|Check|Handle|Commit|Finalize|Complete|Read|Persist)",d["meta"]["name"]):
                    queue.append(b)
                if d["meta"].get("dbRefs") and ("repository" in d["owner"].lower() or
                    any(term in d["meta"]["name"].lower() for term in terms)):
                    queue.append(b)
        sections=[]
        for key in dict.fromkeys(queue):
            d=self.docs[key]
            m=d["meta"]
            lines=self.lines[d["file"]]
            first=m["line"]
            end=m.get("end",first)
            calls=defaultdict(list)
            for kind,b,line,proof in self.out[key]:
                if b not in self.docs or not self.verified(b):
                    continue
                target=self.docs[b]["meta"]["name"]
                if kind=="requests":
                    calls[line].append("HTTP → "+self.ref(b))
                elif not re.search(r"^(Log[A-Z]|WriteAsync|Normalize|GetUtc|Build.*Placeholder)",target):
                    calls[line].append(target+"()")
            facts=[]
            for n in range(first,end+1):
                if n>len(lines):
                    break
                raw=lines[n-1].strip()
                if not raw or raw.startswith(("//","/*","#","[redacted]","*")):
                    continue
                text=sanitized(raw)
                if re.search(r"(?i)password\s*=|secret\s*=|connectionstring\s*=",text):
                    continue
                if calls.get(n):
                    value=", ".join(dict.fromkeys(calls[n]))
                    if "if (" in text or re.search(r"\b\w+\s*=\s*[^=]",text) and re.search(r"\.(Create|Issue)\(",text):
                        value=text
                    facts.append((n,value))
                elif re.search(r"\bif\s*\(|\.\w+\s*=\s*[^=].*;|\.Add(Seconds|Minutes|Hours)\(|\.SaveChanges|\.Where\(|\.Delay\(|\b\w+\s*=\s*\w+\.\w+\(|\bbool\s+\w+\(.+\)\s*=>",text):
                    facts.append((n,text))
            for index,(n,statement) in enumerate(facts):
                if not (statement.endswith(("&&","||")) or statement.count("(")>statement.count(")")):
                    continue
                for extra in lines[n:min(n+3,end)]:
                    clean=sanitized(extra.strip())
                    if not clean or not (clean.startswith(("&&","||")) or statement.endswith(("&&","||"))):
                        break
                    statement+=" "+clean
                facts[index]=(n,statement)
            # Keep complete selected branches. Omitted lines never imply a missing branch.
            sections.append(dict(declaration=self.ref(key),file=d["file"],method=m["name"],
                                 steps=[dict(line=n,action=v) for n,v in facts]))
        return sections[:18]


def verify_response(text,result):
    """Reject unsupported citations and numeric assertions; always attach source-derived references."""
    diag=result["diagnostics"]
    if diag.get("verifiedMatches"):
        diag["verification"]="source-location match"
        return text
    context=diag["context"]
    flows=diag.get("workflow",[])
    refs=[f"{r['file']}:{r['methods'][0].split(':')[-1]} {r['methods'][0].split(':')[0]}" for r in result["evidence"]]
    if not context.strip() and not flows:
        return "Insufficient source evidence."
    if text.startswith("Matching implementations\n"):
        return text
    body=text.split("\n\nSource declarations")[0]
    verified=[]
    for sentence in body.splitlines():
        if not sentence.strip():
            continue
        if re.search(r"(?i)\b(no optional|all values|all fields|no other|only possible|guaranteed|skipped if)\b",sentence):
            continue
        if any(v not in context for v in re.findall(r"\b\d+\b",sentence)):
            continue
        if any(v not in context for v in re.findall(r"[\w./-]+\.(?:cs|tsx?|jsx?|py)\b",sentence)):
            continue
        if any(v not in context for v in re.findall(r"\b[A-Za-z]\w+(?:Async|Controller|Repository|Service)\b",sentence)):
            continue
        if any(v not in context for v in re.findall(r"\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b",sentence)
               if not all(part in context for part in v.split("."))):
            continue
        if re.search(r"(?i)\b(always|never|unconditional|no other|all users|all tenants)\b",sentence):
            continue
        verified.append(sentence)
    diag["verification"]="source spans checked; prose is a model interpretation"
    if flows:
        # Report branch evidence independently of any model summary.
        output=[]
        for section in flows:
            items=section["steps"]
            if not items:
                continue
            def priority(step):
                v=step["action"]
                if re.match(r"^(?:GetEligible|GetUnfinished|GetWaiting|GetLatestReusable|Prepare|Send|Apply|Read|Check|Classify|Update|Commit|Rollback|Reserve)\w*\(\)$",v):
                    return 9
                if re.search(r"\b(?:Deadline|\w+Deadline|\w+AfterUtc)\b|\bif \(!\w+\)|\.SaveChangesAsync\(",v):
                    return 8
                return (6 if "HTTP" in v or re.search(r"Add(Seconds|Minutes)|Delay\(|(?:State|Status)\s*=\s*\w+\.|>=\s*\d",v)
                        else 5 if re.search(r"Verify|Check|Validat|Eligible|Pending|Issue|TryGetValue|Fixed|Deadline|Locked|Reuse|Waiting|Async\(\)$",v)
                        else 3 if v.endswith("()") else 1)
            count=8 if section["declaration"] in refs else 4
            selected=sorted(items,key=priority,reverse=True)[:count]
            for item in items:
                if item not in selected and re.search(r"^bool \w+\(.+\)\s*=>|\.Issue\(|\.Create\(|\.TryGetValue\(|\.SaveChangesAsync\(|\w+State\s*=\s*\w+\.\w+",item["action"]):
                    selected.append(item)
                    if len(selected)>=count+3:
                        break
            selected.sort(key=lambda s:s["line"])
            if section["declaration"] not in refs and not section["file"].endswith((".tsx",".jsx")) and not any(priority(x)>=5 for x in selected):
                continue
            output.append(section["declaration"]+"\n"+" · ".join(f"{s['line']} {s['action']}" for s in selected))
        if output:
            return ("\n".join(verified)+"\n\nSelected source steps (branches may be conditional)\n"+
                    "\n".join(output)).strip()
    if not verified:
        return "Insufficient evidence for a verified answer.\n"+"\n".join(refs)
    return "\n".join(verified)+"\n\nSource declarations\n"+"\n".join(refs)
