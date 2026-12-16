// A single SVG. Blue records and queries link to green GitHub evidence.
function renderGraph(hist,row,live=null){
 const key=live?'livekg':'kg',svg=el(key+'Map'),nav=el(key+'Nav'),jump=live?.jump||go;
 let filter=row.mixed?row.project:null;
 const n=row.id,perPage=6;
 let page=0,details=false;

 function button(label,handler,disabled=false,active=false){
  const b=document.createElement('button');
  b.type='button';b.textContent=label;b.disabled=disabled;b.classList.toggle('active',active);
  b.onclick=()=>{handler();paint()};nav.append(b)
 }
 function paint(){
  nav.replaceChildren();
  const {records,repos}=collectGraph(filter?hist.filter(r=>r.project===filter):hist,live);
  const pages=Math.ceil(records.length/perPage);
  el(key+'Count').textContent=records.length+' 条记录 · '+repos.length+' 个仓库';
  if(row.mixed)for(const p of [null,...data.names.filter(name=>hist.some(r=>r.project===name))]){
   button(p||'全部项目',()=>{filter=p;page=0},false,p===filter)
  }
  if(pages>1){
   button('更早记录',()=>page++,page>=pages-1);
   button('最近记录',()=>page=0,!page);
   if(page)button('较新记录',()=>page--)
  }
  if(!live&&repos.some(r=>r.changes.size))button(details?'收起源码与测试':'源码与测试',()=>details=!details,false,details);
  const nodes=[],edges=[];
  function node(type,x,y,w,title,sub,turn,url='',desc='',hot=false){
   const v={id:'v'+nodes.length,type,x,y,w,title,sub,turn,url,desc,hot};
   nodes.push(v);return v
  }
  function edge(a,b,label,bus=false){
   if(!a||!b)return;
   edges.push({a,b,label,bus})
  }
  const end=records.length-page*perPage,visible=records.slice(Math.max(0,end-perPage),end);
  // Each live query gets its own evidence row, with repeated sources deduplicated.
  const lanes=[];
  let top=14;
  for(const repo of repos){
   const start=top,rows=[];
   if(live){
    const byTurn=new Map();
    for(const change of repo.changes.values()){
     if(!byTurn.has(change.turn))byTurn.set(change.turn,[]);
     byTurn.get(change.turn).push(change)
    }
    for(const group of byTurn.values()){
     group.sort((a,b)=>Number(!!b.cited)-Number(!!a.cited));
     const h=Math.ceil(group.length/3)*64+14;
     rows.push({...group[0],group,y:top+h/2});top+=h
    }
   }else for(const change of repo.changes.values()){
    rows.push({...change,y:top+32});
    top+=(details?172:116)+(details?change.related.size*54:0)
   }
   if(!rows.length)top+=78;
   lanes.push({repo,rows,y:rows.length?(rows[0].y+rows.at(-1).y)/2:start+39})
  }
  const height=Math.max(visible.length*72+24,top+10,repos.length?220:166);
  const mid=height/2,offset=(height-top-10)/2;
  const width=repos.length?1260:620;
  const focus=filter?hist.slice().reverse().find(r=>r.project===filter):row;
  const root=node('project',repos.length?322:456,mid,132,live?'当前会话':row.mixed?filter||'混合会话':row.project,focus?'第 '+focus.id+' 轮':'尚无记录',focus?.id||n,'',focus?.q||'',true);
  visible.forEach((f,i)=>{
   const y=mid+(i-(visible.length-1)/2)*72;
   const text=f.text.startsWith(f.project+'的')?f.text.slice(f.project.length+1):f.text;
   const v=node('project',126,y,222,text,'#'+f.turn+' · '+f.kind+((live||row.mixed&&!filter)&&f.project?' · '+f.project:''),f.turn,'',f.text,f.turn===n);
   v.record=true;edge(v,root,'项目记录')
  });
  for(const {repo,rows,y} of lanes){
   const repoNode=node('repo',697,y+offset,150,repo.full.split('/').pop(),repo.full.split('/')[0],repo.turn,'https://github.com/'+repo.full,repo.full);
   if(!rows.length){
    const mention=node('project',499,y+offset,160,'提及仓库','第 '+repo.turn+' 轮',repo.turn,'',hist[repo.turn-1].q);
    edge(root,mention,'原话');edge(mention,repoNode,'提及')
   }
   for(const c of rows){
    const line=c.y+offset,turn=c.start||c.turn;
    const task=node('project',499,line,174,c.title,(row.mixed&&!filter?c.project+' · ':'')+'#'+turn+(c.turn!==turn?' · #'+c.turn+' 复核':c.cited?' · 引用':' · 查证'),turn,'',hist[turn-1].q,c.turn===n);
    edge(root,task,'查证问题');edge(task,repoNode,'查阅');
    if(live){
     c.group.forEach((item,i)=>{
      const source=item.items[0],dy=(Math.floor(i/3)-(Math.ceil(c.group.length/3)-1)/2)*64;
      const v=node('repo',864+154*(i%3),line+dy,140,source.name,source.sub,item.turn,source.url,source.name,item.cited);
      edge(repoNode,v,item.cited?'引用':'检索',i%3!==0)
     });
     continue
    }
    const add=(id,x,dy=0)=>{
     const s=c.items.find(t=>t.id===id);
     if(!s)return;
     const label=s.name;
     return node('repo',x,line+dy,140,label,id==='current'&&c.previous?'原 '+c.previous+' · '+(c.included?'已含':'未含'):s.sub,id==='current'?c.turn:turn,s.url,id==='pr'?c.summary:s.name,c.turn===n)
    };
    const issue=add('issue',864),pr=add('pr',1018),sha=add('sha',1172);
    edge(repoNode,issue,'收录');edge(issue,pr,'关联');edge(pr,sha,'合入');
    const first=add('first',1018,54),current=add('current',864,54);
    edge(pr,first,'首个包含版本');edge(first,current,'版本对照');
    if(details){
     const src=add('src',1172,54),test=add('test',1172,108);
     edge(sha,src,'修改');edge(src,test,'同次修改');
     [...c.related].forEach((num,i)=>edge(pr,node('repo',1018,line+108+54*i,140,'Issue #'+num,'相关讨论',c.turn,'https://github.com/'+repo.full+'/issues/'+num),'相关讨论'))
    }
   }
  }
  function connector({a,b,label,bus}){
   const cross=a.type!==b.type,vertical=a.x===b.x;
   const x=a.x+a.w/2,u=b.x-b.w/2,m=(x+u)/2;
   const path=bus?'M'+x+' '+a.y+' H782 V'+(b.y-29)+' H'+b.x+' V'+(b.y-22):vertical?'M'+a.x+' '+(a.y+22)+' V'+(b.y-22):'M'+x+' '+a.y+' C'+m+' '+a.y+' '+m+' '+b.y+' '+u+' '+b.y;
   return '<path data-from="'+a.id+'" data-to="'+b.id+'" d="'+path+'" stroke="'+(cross?'#64748b':a.type==='repo'?'#80b9a7':'#8cb5dc')+'" '+(cross?'stroke-dasharray="4 3"':'')+' stroke-width="1.6" fill="none"><title>'+esc(label)+'</title></path>'
  }
  function box(v){
   const blue=v.type==='project',col=blue?'#225a9d':'#09644b',bg=blue?'#eaf3ff':'#e5f7ef';
   const open=v.url?'a href="'+esc(v.url)+'" target="_blank" rel="noopener noreferrer"':'g role="button" tabindex="0" data-n="'+v.turn+'"';
   const label=(s,size)=>{
    let result='',len=0;
    for(const c of String(s)){len+=size*(/[ -~]/.test(c)?.58:1);if(len>v.w-20)return result.slice(0,-1)+'…';result+=c}
    return result
   };
   return '<'+open+(v.record?' data-record="true"':'')+' data-node="'+v.id+'" data-type="'+v.type+'" data-turn="'+v.turn+'" transform="translate('+v.x+' '+v.y+')"><title>'+esc(v.desc||v.title)+'</title>'+
    '<rect x="'+(-v.w/2)+'" y="-22" width="'+v.w+'" height="44" rx="'+(blue?8:21)+'" fill="'+bg+'" stroke="'+(v.hot?col:blue?'#89b4e4':'#78bca5')+'" stroke-width="'+(v.hot?2.3:1.2)+'"/>'+
    '<text y="-2" text-anchor="middle" fill="'+col+'" font-size="14" font-weight="600">'+esc(label(v.title,14))+'</text><text y="15" text-anchor="middle" fill="'+col+'" font-size="12">'+esc(label(v.sub,12))+'</text></'+open.split(' ')[0]+'>'
  }
  svg.setAttribute('viewBox','0 0 '+width+' '+height);
  svg.style.maxWidth=width*1.1+'px';svg.style.minWidth=width*.86+'px';
  svg.innerHTML=edges.map(connector).join('')+nodes.map(box).join('');
  svg.parentElement.scrollTop=0;
  function highlight(id){
   const lit=new Set([id]);
   for(const {a,b} of edges)if(id===a.id||id===b.id){lit.add(a.id);lit.add(b.id)}
   for(const v of svg.querySelectorAll('[data-node]'))v.style.opacity=!id||lit.has(v.dataset.node)?'1':'.35';
   for(const p of svg.querySelectorAll('path'))p.style.opacity=!id||lit.has(p.dataset.from)&&lit.has(p.dataset.to)?'1':'.15'
  }
  svg.onmouseover=svg.onfocusin=e=>highlight(e.target.closest('[data-node]')?.dataset.node);
  svg.onmouseleave=svg.onfocusout=()=>highlight(null);
  svg.onclick=e=>{const v=e.target.closest('[data-n]');if(v)jump(+v.dataset.n)};
  svg.onkeydown=e=>{if(e.key==='Enter'&&e.target.dataset.n)jump(+e.target.dataset.n)}
 }
 paint()
}
