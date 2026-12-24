"""Local manifest discovery. Never run project code."""
import argparse, json, os, stat, sys
from pathlib import Path
from collections import Counter
from xml.etree import ElementTree as ET

SKIP=set('bin obj node_modules dist build coverage vendor target packages __pycache__ venv env out'.split())
LANG=dict(zip('cs fs vb ts tsx js jsx py java kt go rs php rb cpp c h swift dart sql vue'.split(),
'CSharp FSharp VisualBasic TypeScript TypeScript JavaScript JavaScript Python Java Kotlin Go Rust PHP Ruby C++ C Header Swift Dart SQL Vue'.split()))
MARKERS={'package.json':'Node','pom.xml':'Maven','build.gradle':'Gradle','build.gradle.kts':'Gradle','go.mod':'Go','cargo.toml':'Rust','pyproject.toml':'Python','requirements.txt':'Python','setup.py':'Python','composer.json':'PHP','gemfile':'Ruby','pubspec.yaml':'Dart','cmakelists.txt':'CMake','package.swift':'Swift'}

def discover(root, exclude=None):
    root=Path(root).resolve(strict=True)
    if not root.is_dir() or root.parent==root:
        raise ValueError('Choose a project directory, not a drive root')
    counts=Counter()
    projects,solutions,warnings=[],[],[]
    pending=[root]
    while pending:
        folder=pending.pop()
        try:
            entries=sorted(folder.iterdir())
        except OSError:
            warnings.append(str(folder.relative_to(root))+' unreadable')
            continue
        for p in entries:
            name=p.name.lower()
            if name.startswith('.') or name in SKIP: continue
            if exclude and exclude(p): continue
            rel=p.relative_to(root).as_posix()
            try:
                s=p.lstat()
                if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&1024: continue
                if stat.S_ISDIR(s.st_mode):
                    pending.append(p)
                    continue
                if not stat.S_ISREG(s.st_mode): continue
                ext=p.suffix.lower()
                if ext[1:] in LANG: counts[LANG[ext[1:]]]+=1
                if ext in ('.sln','.slnx'): solutions.append(rel)
                net=ext in ('.csproj','.fsproj','.vbproj')
                kind='DotNet' if net else MARKERS.get(name)
                if not kind: continue
                item=dict(name=p.stem if net else folder.name,path=folder.relative_to(root).as_posix(),manifest=rel,type=kind,enabled=True)
                projects.append(item)
                if not net and name!='package.json': continue
                if s.st_size>2000000: raise ValueError()
                data=p.read_bytes()
                if net:
                    if b'<!DOCTYPE' in data.upper() or b'\0' in data: raise ValueError()
                    xml=ET.fromstring(data)
                    sdk=xml.get('Sdk','').lower()
                    item['type']='AspNetCore' if sdk.endswith('.web') else 'WorkerService' if sdk.endswith('.worker') else 'DotNet'
                    item['language']={'.csproj':'CSharp','.fsproj':'FSharp','.vbproj':'VisualBasic'}[ext]
                else:
                    pkg=json.loads(data)
                    deps=set(pkg.get('dependencies',{}))|set(pkg.get('devDependencies',{}))
                    item['frameworks']=sorted(deps & {'react','vue','next','express','@angular/core','svelte'})
            except (OSError,ValueError,LookupError,ET.ParseError,AttributeError,TypeError,RecursionError):
                warnings.append(rel+' metadata unavailable')
    if not projects:
        projects.append(dict(name=root.name,path='.',type='Generic',enabled=True))
        warnings.append('No supported manifests found. Review generic root.')
    return dict(schemaVersion=1,projectName=root.name,rootPath=str(root),projects=projects,solutions=solutions,
                languages=dict(counts),databases=[],warnings=warnings)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('path')
    parser.add_argument('--name')
    parser.add_argument('--out',default='Project.json')
    args=parser.parse_args()
    try:
        result=discover(args.path)
        if args.name: result['projectName']=args.name
        dest=Path(args.out).resolve()
        if dest.is_relative_to(Path(result['rootPath'])): raise ValueError('Choose output outside source tree')
        with dest.open('x',encoding='utf8') as f: json.dump(result,f,indent=2)
        print(dest,len(result['projects']),'entries',len(result['warnings']),'warnings')
    except (OSError,ValueError) as e:
        print(e,file=sys.stderr)
        sys.exit(1)
