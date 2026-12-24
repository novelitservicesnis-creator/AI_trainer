import ast
import hashlib
import json
import os
import re
import tomllib
from pathlib import Path
from xml.etree import ElementTree as ET
from worker import discover, SKIP, MARKERS, LANG, send, save, load

BLOCK = re.compile(r"secret|credential|privatekey|password|connectionstring|appsettings|settings\.|\.config\.|\.config$|\.min\.|\.generated\.|\.g\.cs|\.designer\.cs|\.lock|^id_rsa|^serviceaccount|^launchsettings|^firebase", re.I)
OMIT = SKIP | set("logs log migrations uploads wwwroot cache artifacts publish generated backups keys certificates credentials config configuration secrets testresults".split())
MANIFEST = {".csproj", ".fsproj", ".vbproj"}
EXT = set(LANG) | {"mjs","cjs","html","css","scss","cshtml","scala","lua","r","ex","hs"}
IDENT = re.compile(r"^[\w@./:+*^~<>= -]{1,150}$")


def excluded(p):
    n = p.name.lower()
    if n == "configuration" and p.parent.name.lower() == "administration" and p.parent.parent.name.lower() == "pages":
        return p.is_symlink() or p.is_junction()
    return n.startswith(".") or n in OMIT or BLOCK.search(n) or p.is_symlink() or p.is_junction()


def verify_root(root, folder):
    if not root.is_dir() or root.resolve() != root or root in folder.resolve().parents:
        raise RuntimeError("Invalid or redirected root")
    if any(p.is_junction() or p.is_symlink() for p in [root,*root.parents]):
        raise RuntimeError("Linked root")


def inventory(root, tree):
    for base, dirs, files in os.walk(root):
        kept=[]
        for d in sorted(dirs):
            if excluded(Path(base,d)):
                tree["excludedFolders"].append(dict(path=Path(base,d).relative_to(root).as_posix(),reason="excluded directory"))
            else:
                kept.append(d)
        dirs[:]=kept
        tree["directories"].append(Path(base).relative_to(root).as_posix())
        for name in sorted(files):
            p = Path(base,name)
            if excluded(p) or p.stat().st_nlink > 1 or not p.is_file():
                continue
            if p.suffix.lower() in MANIFEST or name.lower() in MARKERS or p.suffix.lower()[1:] in EXT | {"sln","slnx","graphql","razor","vb","fs","sh","ps1"}:
                if p.resolve().is_relative_to(root):
                    tree["files"].append(p.relative_to(root).as_posix())
                    yield p


def packages(p, text):
    items = []
    if p.suffix.lower() in MANIFEST:
        if "<!DOCTYPE" in text.upper():
            return []
        for node in ET.fromstring(text).iter():
            tag = node.tag.split("}")[-1]
            if tag in ("PackageReference","ProjectReference","FrameworkReference"):
                items.append((node.get("Include","").replace("\\","/"),node.get("Version","")))
            if tag.startswith("TargetFramework"):
                items.append((tag,node.text or ""))
    elif p.name.lower() == "package.json":
        obj = json.loads(text)
        for key in ("dependencies","devDependencies","peerDependencies"):
            items.extend(obj.get(key,{}).items())
    elif p.name.lower() == "pyproject.toml":
        requirements = tomllib.loads(text).get("project",{}).get("dependencies",[])
        for spec in requirements:
            match = re.match(r"^([\w.-]+)\s*([=<>~!.\d]*)",spec)
            if match:
                items.append(match.groups())
    elif p.name.lower() == "requirements.txt":
        items.extend((m[1],m[2] or "") for m in re.finditer(r"(?m)^([\w.-]+)([=<>~!.\d]*)\s*$",text))
    return [{"name":k,"version":v if isinstance(v,str) and re.fullmatch(r"[\d.^~*+<>=a-zA-Z_-]*",v) else ""}
            for k,v in items if IDENT.fullmatch(k) and "://" not in k]


def parse_python(text):
    nodes = list(ast.walk(ast.parse(text)))
    endpoints, rules = [], []
    for fn in nodes:
        if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):
            continue
        for dec in fn.decorator_list:
            if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or not dec.args:
                continue
            path = dec.args[0]
            if dec.func.attr in ("get","put","delete","post","patch","route") and isinstance(path,ast.Constant) and isinstance(path.value,str) and path.value.startswith("/"):
                endpoints.append(dict(name=fn.name,line=dec.lineno,verb=dec.func.attr.upper(),route=path.value.strip("/")))
        for check in ast.walk(fn):
            if isinstance(check,ast.If) and isinstance(check.body[0],(ast.Return,ast.Raise)):
                if not any(isinstance(n,ast.Constant) and isinstance(n.value,str) for n in ast.walk(check.test)):
                    rules.append(dict(name=fn.name,line=check.lineno,condition=ast.unparse(check.test)[:180]))
    return dict(endpoints=endpoints,rules=rules,types=[dict(name=n.name,line=n.lineno,end=n.end_lineno,kind="class") for n in nodes if isinstance(n,ast.ClassDef)],
                methods=[dict(name=n.name,line=n.lineno,end=n.end_lineno,
                         parameters=[a.arg for a in n.args.args],returnType=ast.unparse(n.returns) if n.returns else None,
                         calls=[ast.unparse(c.func) for c in ast.walk(n)
                         if isinstance(c,ast.Call) and isinstance(c.func,ast.Name)]) for n in nodes
                         if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))],
                dependencies=[a.name for n in nodes if isinstance(n,ast.Import) for a in n.names] +
                             [n.module for n in nodes if isinstance(n,ast.ImportFrom) and n.module])


def parse_script(raw, ext):
    from tree_sitter import Language, Parser
    import tree_sitter_typescript as ts
    import tree_sitter_javascript as js
    lang = {"tsx":ts.language_tsx,"ts":ts.language_typescript}.get(ext,js.language)
    stack = [Parser(Language(lang())).parse(raw).root_node]
    result = dict(types=[],methods=[],dependencies=[],endpoints=[])
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        kind = node.type
        if kind == "call_expression":
            fn = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            if fn and args and args.named_child_count and args.named_children[0].type == "string":
                match = re.fullmatch(rb"(?:app|router|server)\.(get|put|post|patch|delete)",fn.text)
                route = args.named_children[0].text[1:-1].decode()
                if match and route.startswith("/"):
                    handler = args.named_children[-1]
                    result["endpoints"].append(dict(verb=match[1].decode().upper(),route=route.strip("/"),
                        line=node.start_point.row+1,name=handler.text.decode() if handler.type=="identifier" else "inline"))
        if kind == "import_statement":
            src = node.child_by_field_name("source")
            if src:
                value = src.text.decode().strip("'\"")
                if IDENT.fullmatch(value) and "://" not in value:
                    result["dependencies"].append(value)
        if kind in ("arrow_function","function_expression"):
            node = node.parent
        elif kind not in ("class_declaration","interface_declaration","function_declaration","method_definition","method_signature"):
            continue
        name = node.child_by_field_name("name") or node.child_by_field_name("key")
        if name and name.type in ("identifier","type_identifier","property_identifier"):
            group = "types" if kind.startswith(("class","interface")) else "methods"
            meta=dict(name=name.text.decode(),kind=kind,line=node.start_point.row+1,end=node.end_point.row+1)
            if group=="methods":
                value=node.child_by_field_name("value") or node
                args=value.child_by_field_name("parameters")
                ret=value.child_by_field_name("return_type")
                meta.update(parameters=[a.text.decode().split("=")[0] for a in args.named_children] if args else [],
                            returnType=ret.text.decode() if ret else None,implemented=kind!="method_signature")
            result[group].append(meta)
    return result


def parse(p, raw, ext):
    text = raw.decode("utf-8-sig")
    if p.name.lower() in MARKERS or p.suffix.lower() in MANIFEST:
        return dict(packages=packages(p,text))
    if ext == "py":
        return parse_python(text)
    if ext in ("ts","tsx","js","jsx","mjs","cjs"):
        return parse_script(raw,ext)
    if ext == "sql":
        return dict(entities=re.findall(r"(?i)\bcreate\s+table\s+([\w.\[\]]+)",text))
    return dict(types=[dict(name=m[1],kind="generic",line=text.count("\n",0,m.start())+1)
                       for m in re.finditer(r"\b(?:class|interface|struct|trait|enum)\s+(\w+)",text)])


def scan(root, folder, name, previous, full=False):
    from snapshot import clean, enrich, timestamp
    send(progress="Discovering projects")
    project = discover(root,excluded)
    project["projectName"] = name
    old = load(previous,"SourceCode",{})
    old_text = {} if full else load(previous,"Sources",{})
    sources,tree={},dict(directories=[],files=[],skipped=[],failed=[],excludedFolders=[])
    files, cs = {}, []
    reused = 0
    for p in inventory(root,tree):
        key = p.relative_to(root).as_posix()
        try:
            raw = p.read_bytes()
        except OSError as exc:
            tree["failed"].append(dict(path=key,reason=type(exc).__name__))
            continue
        if b"\0" in raw or b"-----BEGIN " in raw or (p.suffix.lower()==".sql" and
                re.search(rb"(?im)^\s*insert\s+(?:into\s+)?[\w.\[\]]+.*\bvalues\b",raw) and
                not re.search(rb"(?i)create\s+(proc|trigger|function)",raw)):
            tree["skipped"].append(dict(path=key,reason="binary, private key, or SQL data statement"))
            continue
        digest = hashlib.sha256(raw).hexdigest()
        ext = p.suffix.lower()[1:]
        version = 6 if ext in ("ts","tsx","js","jsx","cjs","mjs") else 5
        changed = key not in old_text or old.get(key,{}).get("hash") != digest or old.get(key,{}).get("parser") != version
        try:
            sources[key]=clean(raw.decode("utf-8-sig")) if changed else old_text[key]
        except UnicodeDecodeError:
            tree["skipped"].append(dict(path=key,reason="not UTF-8"))
            continue
        if ext == "cs":
            cs.append([key,digest,changed])
        if not changed:
            files[key] = old[key]
            reused += 1
            continue
        item = files[key] = dict(hash=digest,language=LANG.get(ext,ext),parser=version)
        if ext != "cs":
            try:
                # Parse Python before line masking. Only structural fields enter metadata.
                item.update(parse(p,raw if ext=="py" else sources[key].encode(),ext))
                enrich(key,sources[key],item)
            except (ValueError, SyntaxError, ET.ParseError, AttributeError, TypeError):
                project["warnings"].append(key+" parse error")
                tree["failed"].append(dict(path=key,reason="parse error"))
    changes=[row for row in cs if row[2]]
    if changes:
        # Keep unchanged trees as binding context. Emit facts only for changed files.
        send(progress=f"Roslyn semantic analysis of {len(changes)} changed files",roslyn=cs)
        for path, data in json.loads(input()).items():
            files[path].update(data)
    send(progress="Generating projections")
    def rows(field):
        return [dict(file=f,**row) for f,item in files.items() for row in item.get(field,[])]
    architecture = dict(applications=project["projects"], components=[
        dict(file=f,name=t["name"],kind=t["kind"],bases=t.get("bases"),role=next(
             (r for r in ("Controller","Service","Repository","Worker") if t["name"].endswith(r)),t["kind"]))
        for f,item in files.items() for t in item.get("types",[])])
    deps = {f:dict(packages=item.get("packages",[]),imports=item.get("dependencies",[]),
                   calls={m["name"]:m["calls"] for m in item.get("methods",[]) if m.get("calls")})
            for f,item in files.items()}
    summary = dict(scannedAt=timestamp(),files=len(files),reused=reused,roslynUpdated=len(changes),removed=len(old.keys()-files.keys()),projects=len(project["projects"]),
                   endpoints=len(rows("endpoints")),rules=len(rows("rules")),warnings=len(project["warnings"]))
    summary["coverage"]=dict(discovered=len(tree["files"]),supported=len(tree["files"]),analyzed=len(files)-len(tree["failed"]),
        skipped=len(tree["skipped"]),failed=len(tree["failed"]),ratio=(len(files)-len(tree["failed"]))/len(tree["files"]) if tree["files"] else 1,
        skippedPaths=tree["skipped"],failedPaths=tree["failed"],excludedFolders=tree["excludedFolders"],
        added=len(files.keys()-old.keys()),deleted=len(old.keys()-files.keys()),changed=sum(1 for k in files.keys() & old.keys() if files[k]["hash"]!=old[k]["hash"]))
    save(folder,"Project",project)
    save(folder,"Sources",sources)
    save(folder,"Inventory",tree)
    save(folder,"Architecture",architecture)
    save(folder,"Dependencies",deps)
    save(folder,"BusinessRules",rows("rules"))
    save(folder,"ApiEndpoints",rows("endpoints"))
    save(folder,"SourceCode",files)
    save(folder,"ScanSummary",summary)
    training=[]
    for path,item in files.items():
        for method in item.get("methods",[]):
            training.append(dict(file=path,line=method.get("line"),end=method.get("end"),
                symbol=method.get("name"),owner=method.get("owner"),kind="method"))
        for endpoint in item.get("endpoints",[]):
            training.append(dict(file=path,line=endpoint.get("line"),
                symbol=endpoint.get("name"),kind="endpoint"))
    save(folder,"TrainingEvidence",dict(project=name,scannedAt=summary["scannedAt"],
        projectManifests=[p.get("manifest") for p in project["projects"]],
        coverage=summary["coverage"],entries=training))
    return summary



