"""Version-local source, dependency and catalog projections."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import shutil
from worker import load, save, send

def timestamp():
    return datetime.now(timezone.utc).isoformat()

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()

SENSITIVE=re.compile(r"""(?ix)
 (?:password|pwd|secret|connectionstring|clientsecret|apikey|api_key|access[_-]?token|private[_-]?key|authorization|bearer)
 [\w"'\s.]{0,25}[:=]\s*['"][^'"\n]+['"]
 |(?:password|pwd|accountkey|sharedaccesssignature)\s*=\s*[^;\s"']+
 |(?:https?|mongodb|postgres)://[^/\s:@]+:[^@\s]+@
 |(?:sk-[A-Za-z0-9_-]{16,}|AKIA[A-Z0-9]{16}|gh[pousr]_\w{24,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+)
 |(?:bearer\s+[\w.-]{16,})|-----BEGIN\s
 |(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})
 """)
def clean(value):
    return "".join(("[redacted]"+("\n" if line.endswith("\n") else "")) if SENSITIVE.search(line) else line
                   for line in value.splitlines(keepends=True))

def enrich(path,text,item):
    facts=item.setdefault("facts",[])
    patterns={"route":r"""(?:<Route\b.*?\bpath=|path\s*:)\s*['"]([^'"]+)""",
              "apiCall":r"""(?:\w+\.(?:get|post|put|delete|patch)(?:<[^;()]*>)?|fetch)\s*\(\s*['"\x60]([^'"\x60?]+)""",
              "component":r"(?:function|class|const)\s+([A-Z]\w+)",
              "schedule":r"\b(setInterval|setTimeout|schedule|CronJob)\s*\(",
              "catch":r"\b(catch|except)\b",
              "sql":r"(?i)\b((?:select|insert into|update|delete from)\s+[\w.*\[\]]+)"}
    for i,line in enumerate(text.splitlines(),1):
        if i>1 and line.lstrip().startswith(("'",'"',"`")):
            line=previous+" "+line
        previous=line[-400:]
        for kind,pattern in patterns.items():
            if match:=re.search(pattern,line):
                facts.append(dict(kind=kind,line=i,target=match[1]))

SECTIONS=("tables","columns","primaryKeys","foreignKeys","indexes","constraints","modules","dependencies",
          "procedures","storedProcedures","views","functions","triggers","relationships")
FIELDS=set("schema name type table column nullable identity maxLength precision scale parentSchema primaryKey foreignKey referencedTable referencedColumn referencedSchema referencedObject parent ordinal included isUnique columns keys source target object referenced constraint isPrimaryKey dataType".split())
def import_metadata(data):
    if isinstance(data,list):
        data={"columns":data} if data and "column" in data[0] else {"tables":data}
    if not isinstance(data,dict) or any(k.lower() in ("rows","records","data") for k in data):
        raise RuntimeError("Expected schema metadata only")
    out={k:[] for k in SECTIONS}
    def fields(row):
        if not isinstance(row,dict) or any(k.lower() in ("rows","records","data") for k in row):
            raise RuntimeError("Records are not allowed in schema imports")
        obj={}
        for key,value in row.items():
            if key not in FIELDS:
                continue
            if isinstance(value,str):
                obj[key]=clean(value)
            elif value is None or isinstance(value,(int,bool,float)):
                obj[key]=value
            elif key in ("columns","keys") and isinstance(value,list):
                obj[key]=[clean(v) if isinstance(v,str) else fields(v) for v in value]
        return obj
    for section in SECTIONS:
        for row in data.get(section,[]):
            obj=fields(row)
            if section=="tables":
                table=obj.get("table") or obj.get("name")
                if not table:
                    raise RuntimeError("Table name missing")
                obj["table"]=table
                for column in obj.pop("columns",[]):
                    column={"name":column} if isinstance(column,str) else column
                    out["columns"].append({**column,"table":table,"schema":obj.get("schema",""),
                                           "column":column.get("name",column.get("column"))})
                for child in ("indexes","constraints","foreignKeys","primaryKeys"):
                    for entry in row.get(child,[]):
                        out[child].append({**fields(entry),"table":table,"schema":obj.get("schema","")})
            if section=="columns":
                obj["column"]=obj.get("column",obj.get("name"))
            out[section].append(obj)
    if not any(out.values()) or any(not c.get("column") or not c.get("table") for c in out["columns"]):
        raise RuntimeError("Missing tables, column identifiers or modules")
    out["primaryKeys"] += [x for x in out["indexes"] if x.get("primaryKey")]
    return out

def catalog(job,folder,previous):
    from discovery import excluded
    root=Path(job["root"])
    sources=load(folder,"Sources",{})
    files=load(folder,"SourceCode",{})
    old=load(previous,"DatabaseSchema",{})
    origin=job.get("importFile")
    if not origin and not (folder/"Catalog.json").exists() and old.get("importPath"):
        origin=old["importPath"]
    if origin:
        path=Path(origin).resolve(strict=True)
        if path.suffix.lower()!=".json" or not path.is_relative_to(root) or path.stat().st_nlink>1 or any(
                excluded(p) for p in [path,*path.parents] if p!=root and p.is_relative_to(root)):
            raise RuntimeError("Only approved schema JSON inside the root may be imported")
        data=import_metadata(json.loads(path.read_text(encoding="utf-8-sig")))
        data["importPath"]=str(path)
        provider="import"
    elif (folder/"Catalog.json").exists():
        data=import_metadata(load(folder,"Catalog"))
        provider="sqlserver"
    else:
        if old.get("provider")=="sqlserver" and job["command"] in ("dbscan","dbrescan","rebuild","refresh"):
            raise RuntimeError("SQL metadata connection unavailable; retained previous knowledge")
        data={k:old.get(k,[]) for k in SECTIONS} if old.get("provider")=="sqlserver" else {k:[] for k in SECTIONS}
        provider=old.get("provider","source") if data["columns"] else "source"
    if provider=="sqlserver" and "counts" in load(previous,"CatalogSummary",{}) and old.get("provider")==provider and job["command"]!="dbrescan" and all(
            data[k]==old.get(k) for k in SECTIONS) and (folder/"SourceCode.json").exists() and (
            folder/"SourceCode.json").read_bytes()==(previous/"SourceCode.json").read_bytes():
        shutil.copyfile(previous/"DatabaseSchema.json",folder/"DatabaseSchema.json")
        summary=load(previous,"CatalogSummary",{})
        summary.update(changed=0,removed=0,updatedAt=timestamp())
        save(folder,"CatalogSummary",summary)
        return summary
    data["provider"]=provider
    data["mappings"]=[]
    for path,text in sources.items():
        if path.endswith(".cs"):
            for match in re.finditer(r'\.Entity<([\w.]+)>\s*\(\s*\)\s*\.ToTable\(\s*"([^"]+)"',text):
                data["mappings"].append(dict(file=path,line=text.count("\n",0,match.start())+1,
                                             entity=match[1],table=match[2],confidence="confirmed"))
    data["entities"]=[dict(file=f,table=t) for f,item in files.items() for t in item.get("entities",[])]
    data["ddl"]=[]
    for path,text in sources.items():
        if not path.lower().endswith(".sql"):
            continue
        for batch in re.split(r"(?im)^\s*GO\s*$",text):
            for m in re.finditer(r"(?im)^\s*(?:CREATE(?:\s+OR\s+ALTER)?|ALTER)\s+(TABLE|PROC(?:EDURE)?|VIEW|FUNCTION|TRIGGER|(?:UNIQUE\s+)?INDEX)\s+([\w.\[\]]+)",batch):
                data["ddl"].append(dict(file=path,type=m[1],name=m[2],definition=batch[m.start():].strip()))
    if provider=="source":
        # DDL evidence is kept separate from authoritative SQL Server metadata.
        for obj in data["ddl"]:
            if obj["type"].upper()!="TABLE":
                continue
            table=obj["name"]
            data["tables"].append(dict(table=table,file=obj["file"]))
            for line in obj["definition"].splitlines()[1:]:
                if re.match(r"^\s*\)",line):
                    break
                match=re.match(r"^\s*\[?(\w+)\]?\s+\[?(\w+)\]?(\s*\([\d, maxMAX]+\))?",line)
                if not match or match[1].lower() in ("constraint","primary","foreign","unique","check","index","on","if","begin","end"):
                    continue
                data["columns"].append(dict(table=table,column=match[1],type=match[2]+(match[3] or ""),file=obj["file"]))
    for row in data["ddl"]:
        row.pop("definition",None)
    objects={}
    for kind in (*SECTIONS,"entities","ddl","mappings"):
        for obj in data[kind]:
            key=".".join(str(x) for x in (obj.get("schema"),obj.get("table") or obj.get("name")) if x)
            if key:
                objects.setdefault(key,{}).setdefault(kind,[]).append(obj)
    hashes={key:digest(items) for key,items in objects.items()}
    prior=old.get("hashes",{})
    data["hashes"]=hashes
    summary=dict(provider=provider,updatedAt=timestamp(),objects=len(objects),columns=len(data["columns"]),
                 changed=sum(prior.get(k)!=h for k,h in hashes.items()),removed=len(prior.keys()-hashes.keys()))
    if provider=="sqlserver":
        summary["objects"]=len(data["tables"])+len(data["modules"])
        summary["counts"]={k:len(data[k]) for k in SECTIONS if data[k]}
        summary["counts"]["indexes"]=len({(i["schema"],i["table"],i["name"]) for i in data["indexes"]})
    save(folder,"DatabaseSchema",data)
    save(folder,"CatalogSummary",summary)
    return summary

def build_graph(folder,previous):
    from knowledge import graph,records
    from relationships import build, VERSION
    cached=load(previous,"Relationships",{})
    if (cached.get("version")==VERSION and (previous/"Graph.json").exists()
            and (folder/"SourceCode.json").read_bytes()==(previous/"SourceCode.json").read_bytes()
            and load(previous,"DatabaseSchema",{}).get("hashes")==load(folder,"DatabaseSchema",{}).get("hashes")):
        shutil.copyfile(previous/"Graph.json",folder/"Graph.json")
        cached["summary"].update(updated=0,reused=len(cached["files"]),removed=0)
        save(folder,"Relationships",cached)
        return cached["summary"]
    source,_,docs=records(folder)
    edges,_=graph(docs,source)
    links=[]
    unique={}
    for k,d in docs.items():
        if d["kind"]=="method" and d["meta"].get("implemented",True):
            name=d["meta"]["name"]
            unique[name]=k if name not in unique else None
    for k,d in docs.items():
        for call in d["meta"].get("calls",[]):
            candidate=unique.get(call)
            if candidate and candidate!=k and candidate not in edges[k] and len(call)>6:
                links.append([k,"calls",candidate,"inferred"])
    catalog=load(folder,"DatabaseSchema",{})
    for row in catalog.get("mappings",[]):
        links.append([row["entity"],"mapsTo",row["table"],"confirmed"])
    for row in catalog.get("foreignKeys",[]):
        links.append([row.get("table"),"foreignKey",row.get("referencedTable"),"confirmed"])
    for row in catalog.get("dependencies",[]):
        links.append([row.get("name"),"references",row.get("referencedObject"),"confirmed"])
    endpoints=load(folder,"ApiEndpoints",[])
    for a,targets in edges.items():
        for b in sorted(targets):
            dest=docs[b]
            symbol=dest["file"]+"#"+dest["meta"].get("symbol","")
            confirmed=symbol in docs[a]["meta"].get("links",[])
            links.append([a,"calls",b,"confirmed" if confirmed else "inferred"])
    for k,d in docs.items():
        for table in d["meta"].get("dbRefs",[]):
            if table not in d["meta"].get("operations",[]):
                links.append([k,"database",table,"inferred"])
    for path,item in source.items():
        for t in item.get("types",[]):
            for parent in t.get("bases") or []:
                links.append([path+"#"+t["name"],"inherits/implements",parent,"confirmed"])
        for fact in item.get("facts",[]):
            if fact["kind"]=="registration" and fact.get("target"):
                if pair:=re.search(r"<([\w.]+),\s*([\w.]+)>",fact["target"]):
                    links.append([pair[1],"registeredAs",pair[2],"confirmed"])
            if fact["kind"]=="apiCall":
                uri=fact["target"].lower().strip("/").split("$")[0].rstrip("/")
                for route in endpoints:
                    if len(uri)>4 and route["route"].lower().split("{")[0].rstrip("/").endswith(uri):
                        links.append([path+":"+str(fact["line"]),"requests",route["file"]+":"+str(route["line"]),"inferred"])
            if fact.get("target") and fact["kind"] in ("registration","mapping","apiCall","route","worker"):
                links.append([path+":"+str(fact["line"]),fact["kind"],fact["target"],
                              "confirmed" if fact["kind"]=="worker" else "inferred"])
    summary=build(folder,previous,source,docs,edges,links,endpoints)
    save(folder,"Graph",dict(edges=links,nodes={k:[d["file"],d["meta"]["name"],d["meta"]["line"]] for k,d in docs.items()}))
    return summary

def process(job):
    from discovery import scan,verify_root
    from knowledge import execute
    cmd=job["command"]
    folder,previous,active=(Path(job[k]) for k in ("dir","previous","active"))
    root=Path(job["root"])
    if cmd=="tool":
        from tools_local import dispatch
        return dispatch(folder,job)
    if cmd in ("chat","evaluate"):
        from tools_local import direct
        if cmd=="chat" and (answer:=direct(folder,job["question"])):
            return answer
        return execute(folder,cmd,job["question"])
    verify_root(root,folder)
    if cmd in ("scan","rescan","refresh","rebuild"):
        result=scan(root,folder,job["project"],previous,cmd!="refresh")
    else:
        for name in ("Project","Inventory","Sources","SourceCode","ScanSummary","TrainingEvidence","Architecture","ApiEndpoints","BusinessRules","Dependencies"):
            if (previous/(name+".json")).exists():
                shutil.copyfile(previous/(name+".json"),folder/(name+".json"))
        result={}
    if cmd=="index":
        for name in ("DatabaseSchema","CatalogSummary"):
            if (previous/(name+".json")).exists():
                shutil.copyfile(previous/(name+".json"),folder/(name+".json"))
    else:
        result["database"]=catalog(job,folder,previous)
    if (folder/"SourceCode.json").exists():
        result["relationships"]=build_graph(folder,previous)
    if (folder/"DatabaseSchema.json").exists():
        from database import build_links
        result["databaseLinks"]=build_links(folder,previous,cmd=="dbrescan")
    if cmd in ("scan","rescan","dbscan","dbrescan"):
        return result
    if not (folder/"Sources.json").exists():
        raise RuntimeError("Run scan first")
    from knowledge import fingerprint
    current=load(active,"Index",{})
    if cmd!="rebuild" and current.get("digest")==fingerprint(folder) and (active/"chunk-vectors").exists():
        shutil.copytree(active/"chunk-vectors",folder/"chunk-vectors")
        if result.get("relationships",{}).get("updated")==0 and (active/"Evaluation.json").exists():
            shutil.copyfile(active/"Evaluation.json",folder/"Evaluation.json")
        current.update(updated=0,removed=0)
        save(folder,"Index",current)
        result["index"]=current
        return result
    if cmd!="rebuild" and (active/"chunk-vectors").exists():
        shutil.copytree(active/"chunk-vectors",folder/"chunk-vectors")
    result["index"]=execute(folder,cmd,None)
    return result
