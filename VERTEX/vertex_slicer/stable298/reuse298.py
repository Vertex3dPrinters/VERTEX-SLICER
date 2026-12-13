from comp298 import *
import re,hashlib
old=base.parent/'n15'
oldroot=old/'d/destdir/usr/local'
for name in ['z3','OCCT']:
    def urlhash(folder):
        source=(folder/'deps'/('+'+name)/(name+'.cmake')).read_text(encoding='utf8')
        return re.search(r'SHA256=([a-f0-9]{64})',source)[1]
    assert urlhash(src)==urlhash(old/'s')
    recipe=old/'d/builds'/name
    info=(recipe/'CMakeCache.txt').read_text(encoding='utf8')
    assert 'CMAKE_BUILD_TYPE:STRING=Release' in info and 'CMAKE_GENERATOR:INTERNAL=Ninja' in info
    files=(recipe/'install_manifest.txt').read_text(encoding='utf8').splitlines()
    for entry in files:
        f=Path(entry)
        rel=f.relative_to(oldroot)
        assert not '..' in rel.parts
        target=prefix/rel
        target.parent.mkdir(exist_ok=True,parents=True)
        if f.suffix.lower() in ['.cmake','.pc','.bat','.tcl','.cfg']:
            data=f.read_bytes().replace(oldroot.as_posix().encode(),prefix.as_posix().encode()).replace(str(oldroot).encode(),str(prefix).encode())
            target.write_bytes(data)
        else:
            if not target.exists() or target.stat().st_size!=f.stat().st_size:shutil.copyfile(f,target)
            if f.suffix=='.lib':
                with f.open('rb') as orig,target.open('rb') as copy:assert hashlib.file_digest(orig,'sha256').digest()==hashlib.file_digest(copy,'sha256').digest()
    print(name,len(files),urlhash(src),'PASS')
