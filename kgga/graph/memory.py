"""Local graph memory adapter. Never consumes case IDs, turn annotations or expected answers."""
import re,json,sqlite3
from pathlib import Path
root=Path(__file__).resolve().parents[2]
load=lambda name:json.loads((root/'data'/(name+'.json')).read_text())
tokens=re.compile(r'[A-Za-z][\w.-]*/[\w.-]+|[A-Za-z]+-\d+|v?\d+\.\d+\.\d+|[a-f0-9]{10,40}',re.ASCII)
def entities(text):
 return sorted(set(tokens.findall(text)+re.findall('「([^」]+)」',text)))
def event(t):
 for kind,pat in [('更正','更正'),('撤回','撤回|取消|回滚'),('签批','已签|批准了'),('待定','等签字|申请|计划'),('封存','封存'),('验收','验收'),('生效','已部署|正式发布')]:
  if re.search(pat,t):return kind
 return '登记'
class Graph:
 def __init__(self,path):
  self.db=sqlite3.connect(path)
  self.db.executescript('''CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,body TEXT,kind TEXT);
  CREATE TABLE IF NOT EXISTS links(entity TEXT,id INTEGER,PRIMARY KEY(entity,id));
  CREATE TABLE IF NOT EXISTS updates(old INTEGER,new INTEGER,entity TEXT,PRIMARY KEY(old,new,entity));
  CREATE TABLE IF NOT EXISTS digest(entity TEXT PRIMARY KEY,n INTEGER,last INTEGER);
  CREATE TABLE IF NOT EXISTS repo(groupid TEXT,k TEXT,v TEXT,PRIMARY KEY(groupid,k));''')
 def write(self,i,q,ids=None):
  ids=entities(q) if ids is None else sorted(set(ids));kind=event(q)
  with self.db as c:
   c.execute('insert into events values(?,?,?)',(i,q,kind))
   for x in ids:
    if kind in ('签批','撤回','更正') and re.fullmatch('[A-Z]-?\d+',x):
     c.execute('insert into updates select max(id),?,? from links where entity=? group by entity',(i,x,x))
    c.execute('insert into links values(?,?)',(x,i))
  return ids,kind
 def consolidate(self):
  with self.db as c:
   c.execute('replace into digest select entity,count(*),max(id) from links group by entity')
   c.execute('create index if not exists by_record on links(id)')
  return dict(self.db.execute('select entity,n from digest order by n desc'))
 def recall(self,seeds,allow=None):
  seen=set();ids=set();wave=set(seeds)
  for _ in range(8):
   if not wave:break
   seen.update(wave);nxt=set()
   for x in wave:
    for i,kind in self.db.execute('select id,kind from links join events using(id) where entity=?',(x,)):
     if kind=='待办' and x not in seeds:continue
     ids.add(i)
     if kind not in ('待办','另案'):
      nxt.update(v for v, in self.db.execute('select entity from links where id=?',(i,)) if not allow or allow(i,v))
   wave=nxt-seen
  records={str(i):q for i,q in self.db.execute('select id,body from events order by id') if i in ids}
  return records,{}
