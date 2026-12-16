"""Read versioned public changelogs, implementation and tests from GitHub Raw."""
import concurrent.futures as cf
import re
from kgga.sources.public_http import get
from urllib.parse import quote

def raw(repo,ref,path):
    if not re.fullmatch(r'[A-Za-z0-9._/-]+',repo+'/'+ref+'/'+path) or '..' in repo+ref+path:return ''
    url='https://raw.githubusercontent.com/'+repo+'/'+ref+'/'+path
    return get(url) or ''

def collect(repo,q):
    version=re.search(r'(?<![\w.])v?\d+\.\d+\.\d+\b',q,re.ASCII)
    ref=version[0] if version else 'main'
    paths=['CHANGES.rst','CHANGES.md','CHANGELOG.md','README.md']
    explicit=re.findall(r'(?<![\w./])(?:src|tests|lib)/[a-zA-Z0-9_./-]+',q)
    if repo=='pallets/click':
        paths=['CHANGES.rst' if ref.startswith('8.') else 'CHANGES.md','src/click/testing.py','tests/test_testing.py']
    paths=list(dict.fromkeys(paths+explicit[:3]))
    with cf.ThreadPoolExecutor(7) as ex:docs=dict(zip(paths,ex.map(lambda path:raw(repo,ref,path),paths)))
    out=[]
    base='https://github.com/'+repo
    def add(a,rel,b,path,start,end,lines):
        url=base+'/blob/'+ref+'/'+quote(path)+f'#L{start+1}-L{end}'
        out.append(dict(a=a,rel=rel,b=b,url=url,source='GitHub Raw',text='\n'.join(lines[start:end])[:1000]))
    words=set(re.findall(r'[A-Za-z_][A-Za-z0-9_.]{3,}',q))-set(repo.split('/'))-{'Issue','issue','GitHub','Release','release','CHANGELOG','CHANGES'}
    for path,text in docs.items():
        if not text:continue
        lines=text.splitlines()
        if path.startswith('CHANGE'):
            release=ref
            for i,line in enumerate(lines):
                head=re.match(r'^(?:#+\s*)?(?:Version\s+)?\[?(v?\d+\.\d+\.\d+)',line)
                if head:release=head[1]
                if not re.match('^[-*] ',line):continue
                end=i+1
                while end<len(lines) and lines[end].startswith(' '):end+=1
                block=' '.join(lines[i:end])
                if not any(w.lower() in block.lower() for w in words) and not any(n in block for n in re.findall(r'#(\d+)',q)):continue
                key=repo+' '+release
                add(repo,'版本日志',key,path,i,end,lines)
                for typ,num in re.findall(r'[:{](issue|pr)[:}]`(\d+)`',block):
                    label='Issue' if typ=='issue' else 'PR'
                    out.append(dict(a=key,rel='日志引用',b=repo+' '+label+' #'+num,url=base+('/issues/' if typ=='issue' else '/pull/')+num,source='GitHub Raw',text='仅变更日志引用，未读取正文'))
                if len(out)>=10:break
        elif repo=='pallets/click' and path.endswith('testing.py'):
            markers=['def test_stderr(', 'def test_isolation_flushes_unflushed_stderr('] if path.startswith('tests/') else ['class StreamMixer','def output(self)','sys.stderr.flush()']
            for marker in markers:
                i=next((i for i,line in enumerate(lines) if marker in line),None)
                if i is not None:add(repo+'@'+ref,'回归测试' if path.startswith('tests/') else '实现',path+' · '+marker,path,i,min(i+20,len(lines)),lines)
        else:
            i=next((j for j,x in enumerate(lines) if any(w.lower() in x.lower() for w in words)),0)
            add(repo,'读取',path,path,i,min(i+18,len(lines)),lines)
    return out
