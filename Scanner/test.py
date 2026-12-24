from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess,sys,json
with TemporaryDirectory() as d:
    root=Path(d)/'Demo'
    for file,data in {'Api/A.csproj':'<Project Sdk="Microsoft.NET.Sdk.Web"/>','Api/X.cs':'secret','Web/package.json':'{"dependencies":{"react":"1"}}','node_modules/a/package.json':'{}','Web/a.tsx':'','bad/package.json':'{','x.sln':'','Api/appsettings.json':'secret'}.items():
        p=root/file
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(data)
    cmd=[sys.executable,'-I','scan.py',str(root),'--out',d+'/Project.json']
    subprocess.run(cmd,check=True)
    data=Path(cmd[-1]).read_text()
    j=json.loads(data)
    assert len(j['projects'])==3 and len(j['warnings'])==1
    assert 'secret' not in data and 'AspNetCore' in data and 'react' in data
    assert j['languages']=={'CSharp':1,'TypeScript':1}
    assert subprocess.run(cmd,capture_output=True).returncode==1
    assert subprocess.run(cmd[:-1]+[str(root/'out.json')],capture_output=True).returncode==1
    print('Passed')
