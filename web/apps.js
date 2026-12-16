// Source links are resolved from the model's evidence rows and the Git snapshot.
function sources(x){
 const home='https://github.com/'+x.repo;
 return [
  ['issue','Issue #'+x.issue,home+'/issues/'+x.issue,'问题反馈'],
  ['pr','PR #'+x.pr,home+'/pull/'+x.pr,'改动说明'],
  ['sha',x.sha.slice(0,10),home+'/commit/'+x.sha,'合入提交'],
  ['src',x.src?.split('/').pop(),home+'/blob/'+x.sha+'/'+x.src,'源码'],
  ['test',x.test?.split('/').pop(),home+'/blob/'+x.sha+'/'+x.test,'回归测试'],
  ['first',x.first,home+'/tree/'+x.first,'首个包含版本'],
  ['current',x.current,home+'/tree/'+x.current,x.included?'现用 · 已含':'现用 · 未含']
 ].filter(v=>v[1]).map(([id,name,url,sub])=>({id,name,url,sub}));
}
const repositories=[
 ['pallets/jinja',/Jinja/i],['Python-Markdown/markdown',/Python-Markdown/i],['python-babel/babel',/Babel/i]
];
// Keep each upstream change once, even when the final review revisits it.
function collectGraph(hist,live){
 const records=[],repos=new Map();
 function repository(full,turn){
  if(!repos.has(full))repos.set(full,{full,turn,changes:new Map()});
  return repos.get(full)
 }
 for(const r of hist){
  const facts=live?(r.facts?.length?r.facts:r.decision?[{quote:r.decision,kind:r.kind}]:[]):r.fact?[r.fact]:[];
  for(const f of facts){
   records.push({turn:r.id,text:f.quote,kind:f.retired_by<=hist.length&&f.retired_by?'已撤回':f.kind,project:f.project||r.project});
   if(!live)for(const [repo,pattern] of repositories)if(pattern.test(f.quote))repository(repo,r.id)
  }
  if(live){
   for(const [i,o] of (r.graphDocs||[]).entries()){
    if(!o.a||!o.url?.startsWith('https://'))continue;
    const repo=repository(o.a,r.id),key=r.keys[i];
    const name=String(o.b).replace(o.a+' ','');
    repo.changes.set(key,{turn:r.id,title:r.q,project:r.project,items:[{name,sub:o.rel,url:o.url}],cited:r.cited?.includes(key)})
   }
   continue
  }
  for(const x of r.evidence||[]){
   const repo=repository(x.repo,r.id),key=r.project+'#'+x.pr,prior=repo.changes.get(key);
   if(prior?.turn===r.id){if(prior.issue!==x.issue)prior.related.add(x.issue);continue}
   repo.changes.set(key,{...x,project:r.project,turn:r.id,title:prior?.title||r.title,start:prior?.start||r.id,
    items:sources(x),previous:prior?.current!==x.current?prior?.current:null,related:prior?.related||new Set()})
  }
 }
 return {records,repos:[...repos.values()]}
}
