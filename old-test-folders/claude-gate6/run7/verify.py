import zipfile,sys
from pathlib import Path
z=zipfile.ZipFile("speed7.zip"); root=Path("last"); names=set(); bad=[]
for i in z.infolist():
    if i.is_dir(): continue
    n=i.filename.replace("\\","/"); names.add(n); p=root/n
    if not p.exists() or p.read_bytes()!=z.read(i): bad.append(n)
extra=[str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p.relative_to(root).as_posix() not in names]
print(len(names),"files, changed/missing:",bad,"extra:",len(extra),extra[:15])
