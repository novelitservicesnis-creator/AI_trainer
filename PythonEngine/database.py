"""Static database evidence in the selected project version. No connection or SQL execution."""
from collections import defaultdict, deque
import re
import shutil
from worker import load, save

VERSION=3
TOOLS=("GetDatabaseDependencies","GetDatabaseUsage","GetDatabaseImpact","DescribeDatabaseObject")
IDENT=r"\[?\w+\]?(?:\.\[?\w+\]?)?"
SQL=re.compile(r"\b(from|join|update|insert\s+into|merge\s+into|exec(?:ute)?)\s+("+IDENT+r")",re.I)
PROC=re.compile(r'(?:SqlCommand|CommandText\s*=|(?:Query|Execute)\w*(?:<[^>]+>)?)\s*\(?\s*"('+IDENT+r')"',re.I)


def clean(name):
    return name.replace("[","").replace("]","")


def qualified(row):
    return clean(".".join(filter(None,[row.get("schema"),row.get("table") or row.get("name")])))


def extract(path,item,text):
    lines=text.splitlines()
    uses=[]
    repositories=dict(re.findall(r"\bclass\s+(\w+)\s*:\s*\w+Repository<(\w+)>",text))
    for i,m in enumerate(item.get("methods",[])):
        key=f"{path}#method{i}"
        body=lines[m["line"]-1:m["end"]]
        block="\n".join(body)
        api="Dapper" if re.search(r"\.(Query|Execute)(?:First|Single|Scalar|Multiple)?\w*(?:<|\()",block) else "SQL"
        if re.search(r"SqlCommand|CommandText|CreateCommand",block):
            api="ADO.NET"
        elif re.search(r"FromSql|ExecuteSql|SqlQuery",block):
            api="EF SQL"
        for n,line in enumerate(body,m["line"]):
            if line.lstrip().startswith(("//","*","/*")):
                continue
            if m.get("owner") in repositories and re.search(r"\bDbSet\b(?!\s*<)",line):
                uses.append([key,n,repositories[m["owner"]],"EF repository"])
            for match in re.finditer(r"\.Set\s*<(\w+)>\s*\(",line):
                uses.append([key,n,match[1],"EF Set"])
            for match in SQL.finditer(line):
                if '"' in block and not re.match(r"\s+in\b",line[match.end():]):
                    uses.append([key,n,clean(match[2]),api+" "+match[1]])
            for match in PROC.finditer(line):
                uses.append([key,n,clean(match[1]),api+" command"])
    sets=re.findall(r"\bDbSet<(\w+)>\s+(\w+)",text)
    maps=re.findall(r'\.Entity<(\w+)>\s*\([^;]*?\.ToTable\(\s*"([\w.]+)"(?:,\s*"(\w+)")?',text)
    return dict(hash=item["hash"],uses=uses,sets=sets,maps=maps)


def build_links(folder,previous,full):
    from snapshot import digest
    schema=load(folder,"DatabaseSchema",{})
    sources=load(folder,"SourceCode",{})
    old={} if full else load(previous,"DatabaseLinks",{})
    if old.get("version")!=VERSION:
        old={}
    relationships=load(folder,"Relationships",{})
    stamp=digest([schema.get("hashes"),schema.get("provider"),relationships.get("version"),
                  [(f,v["hash"]) for f,v in sources.items()]])
    if old.get("stamp")==stamp:
        shutil.copyfile(previous/"DatabaseLinks.json",folder/"DatabaseLinks.json")
        return dict(old["counts"],updatedFiles=0,reused=True)
    files={}
    texts=None
    updated=0
    for path,item in sources.items():
        if not path.lower().endswith(".cs"):
            continue
        cached=old.get("files",{}).get(path,{})
        if cached.get("hash")!=item["hash"]:
            if texts is None:
                texts=load(folder,"Sources",{})
            cached=extract(path,item,texts.get(path,""))
            updated+=1
        files[path]=cached
    names=defaultdict(set)
    objects={}
    for section in ("tables","modules","views","functions","procedures","storedProcedures","triggers"):
        for row in schema.get(section,[]):
            obj=qualified(row)
            if obj:
                objects[obj]=row.get("type") or section
                for alias in (obj,obj.split(".")[-1]):
                    names[alias.casefold()].add(obj)

    def resolve(name):
        options=names.get(clean(name).casefold(),set())
        return next(iter(options)) if len(options)==1 else None

    deps=set()
    for section in ("foreignKeys","dependencies","modules"):
        for row in schema.get(section,[]):
            target=row.get("referencedTable") or row.get("referencedObject") or row.get("parent")
            if target:
                other=resolve(".".join(filter(None,[row.get("referencedSchema") or row.get("parentSchema"),target])))
                if other and qualified(row) in objects:
                    deps.add((qualified(row),other,row.get("name") if section=="foreignKeys" else section))
    aliases=defaultdict(set)
    for info in files.values():
        for entity,table,owner in info["maps"]:
            aliases[entity].add(".".join(filter(None,[owner,table])))
    for info in files.values():
        for entity,prop in info["sets"]:
            aliases[prop].update(aliases.get(entity) or [prop])
            if entity not in aliases:
                aliases[entity].add(prop)
    usages=set()
    graph=load(folder,"Graph",{}).get("nodes",{})
    def add(key,line,name,kind):
        targets=aliases.get(name,{name}) if kind in ("EF Set","EF / LINQ","EF repository") else {name}
        if len(targets)==1 and (obj:=resolve(next(iter(targets)))) and key in graph:
            usages.add((obj,key,line,kind))
    for key,kind,target,line,_ in relationships.get("sites",[]):
        if kind=="database":
            add(key,line,target,"EF / LINQ")
    for info in files.values():
        for args in info["uses"]:
            add(*args)
    counts=dict(objects=len(objects),dependencies=len(deps),uses=len(usages),files=len(files))
    save(folder,"DatabaseLinks",dict(version=VERSION,stamp=stamp,files=files,objects=objects,
         dependencies=sorted(deps),uses=sorted(usages),counts=counts))
    return dict(counts,updatedFiles=updated,reused=False)


def find(data,query):
    words=clean(query).casefold()
    matches=[obj for obj in data["objects"] if re.search(r"(?<!\w)"+re.escape(obj.casefold())+r"(?!\w)",words)]
    if not matches:
        matches=[obj for obj in data["objects"] if re.search(r"(?<!\w)"+re.escape(obj.split(".")[-1].casefold())+r"(?!\w)",words)]
    return matches[0] if len(matches)==1 else None


def rows(folder,data,obj,tool,section=None):
    if tool=="DescribeDatabaseObject":
        schema=load(folder,"DatabaseSchema")
        for group in ([section] if section else ["tables","columns","primaryKeys","foreignKeys","indexes","constraints","modules"]):
            for row in schema.get(group,[]):
                if qualified(row)==obj:
                    yield dict(section=group,**row)
        return
    affected={obj}
    if tool!="GetDatabaseUsage":
        queue=deque([obj])
        while queue:
            current=queue.popleft()
            for a,b,k in data["dependencies"]:
                if b==current or (current==obj and a==obj):
                    yield dict(source=a,target=b,relation=k)
                if b==current and a not in affected and tool=="GetDatabaseImpact":
                    affected.add(a)
                    queue.append(a)
        if tool=="GetDatabaseDependencies":
            return
    nodes=load(folder,"Graph",{}).get("nodes",{})
    back=defaultdict(list)
    if tool=="GetDatabaseImpact":
        for a,k,b,n,p in load(folder,"Relationships",{}).get("sites",[]):
            if k in ("calls","requests") and a in nodes:
                back[b].append((a,n,k,p))
    queue=deque((key,line,kind,o,[],"static") for o,key,line,kind in data["uses"] if o in affected)
    seen=set()
    while queue:
        key,line,kind,o,chain,proof=queue.popleft()
        identity=(key,line,o,chain[-1] if chain else None)
        if identity in seen:
            continue
        seen.add(identity)
        path,name,_=nodes[key]
        flow=[f"{path}:{line} {name} ({kind}, {proof})",*chain]
        yield dict(object=o,file=path,method=name,line=line,operation=kind,flow=flow)
        if len(flow)<9:
            for a,n,k,p in back[key]:
                queue.append((a,n,k,o,flow,p))


def answer(folder,question):
    q=question.casefold()
    if not re.search(r"\b(table|database|schema|columns?|indexes|index|indices|fields?|keys?|constraints?|triggers?|procedure|dependencies|impact|view|nullable|foreign|dbo|db)\b",q):
        return
    data=load(folder,"DatabaseLinks",{})
    if not data or not (obj:=find(data,question)):
        return
    tool="DescribeDatabaseObject"
    section=None
    if re.search(r"impact|affect|break|upstream|callers|flow|frontend",q):
        tool="GetDatabaseImpact"
    elif re.search(r"depend|relat|rel(?:y|ies|ied) on|references|referenced by",q):
        tool="GetDatabaseDependencies"
    elif re.search(r"\b(uses?|access\w*|touch\w*|queries|reads?|writes?|methods?|repositories|code)\b",q):
        tool="GetDatabaseUsage"
    else:
        for pattern,group in [("primary|unique identifier","primaryKeys"),("foreign","foreignKeys"),("index|indices","indexes"),("constraint","constraints"),("column|field|nullable|data type","columns")]:
            if re.search(pattern,q):
                section=group
                break
    from itertools import islice
    matches=rows(folder,data,obj,tool,section)
    if tool=="GetDatabaseImpact" and re.search(r"frontend|react|browser",q):
        matches=(r for r in matches if r.get("operation")=="requests")
    if section=="columns":
        columns=list(matches)
        qualified_column=re.search(re.escape(obj.casefold())+r"\.(\w+)",clean(q))
        if qualified_column:
            columns=[r for r in columns if r["column"].casefold()==qualified_column[1]]
        named=[r for r in columns if re.search(r"\b"+re.escape(r["column"].casefold())+r"\b",q)]
        matches=named or columns
    refs=list(islice(matches,51))
    label=load(folder,"CatalogSummary",{}).get("provider","unknown")
    lines=[f"{obj} ({label}, {tool})"]
    if section=="columns" and len(matches)==1 and "nullable" in matches[0]:
        lines.append("NULL allowed." if matches[0]["nullable"] else "NULL disallowed.")
        if "blank" in q:
            lines.append("Nullability alone cannot establish whether an empty string is accepted.")
    if section=="columns" and re.search(r"how many|count",q):
        lines.append(f"{len(matches)} columns")
    for r in refs[:50]:
        lines.append(" → ".join(r["flow"]+[r["object"]]) if "flow" in r else
                     ", ".join(f"{k}={v}" for k,v in r.items() if v is not None))
    if not refs:
        lines.append("No matching evidence in this snapshot.")
    if len(refs)>50:
        lines.append("First 50 matches. Use the paged tool for more.")
    return "\n".join(lines),refs[:50],tool
