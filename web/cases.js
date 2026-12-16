const el=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const link=s=>/^https:\/\//.test(s)?'<a href="'+esc(s)+'" target="_blank" rel="noopener noreferrer">'+esc(s)+'</a>':esc(s);
(()=>{
const $=s=>document.querySelector(s),feed=$('.feed');
const btn=(n,label,c='')=>'<button class="'+c+'" data-n="'+n+'">'+esc(label)+'</button>';
const labels={graph:'KG-GA · 有图',plain:'GA · 无图'};
const doc=k=>data.docs[k];
const href=(k,title)=>'<a href="'+esc(doc(k).url)+'" target="_blank" rel="noopener noreferrer">'+esc(title)+'</a>';
function inline(s,r){
 return s.split(/(\[[^\]\n]+\]\(https:\/\/[^)\n]+\))/g).map((piece,i)=>{
  if(i%2){const at=piece.indexOf('](');return '<a target="_blank" rel="noopener noreferrer" href="'+esc(piece.slice(at+2,-1))+'">'+esc(piece.slice(1,at))+'</a>'}
  return piece.split(/(https:\/\/[^\s)\]<>，。]+)/).map((chunk,i)=>i%2?link(chunk):citations(chunk,r)).join('')
 }).join('')
}
function citations(s,r){
 return esc(s).replace(/\[([0-9 ,，–-]+)\]/g,(all,inside)=>{
  const refs=[];
  for(const item of inside.split(/[,，]/)){
   const m=item.match(/^ *(\d{1,4})(?: *[-–] *(\d{1,4}))? *$/);
   if(!m||!r.keys[m[1]-1]||!r.keys[(m[2]||m[1])-1])return all;
   for(let i=+m[1];i<=+(m[2]||m[1]);i++)refs.push(href(r.keys[i-1],'['+i+']'))
  }
  return refs.join('')||all
 }).replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/`([^`]+)`/g,'<code>$1</code>')
}
function cited(r){
 const lines=r.a.split(/\r?\n/),output=[];
 const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
 for(let i=0;i<lines.length;i++){
  const line=lines[i];
  if(line.trim().startsWith('```')){
   const code=[];
   while(++i<lines.length&&!lines[i].trim().startsWith('```'))code.push(lines[i]);
   output.push('<pre class="code">'+esc(code.join('\n'))+'</pre>');continue
  }
  if(line.includes('|')&&/^\s*\|[ :|-]+\|\s*$/.test(lines[i+1]||'')){
   const body=(s,tag)=>'<tr>'+cells(s).map(v=>'<'+tag+'>'+inline(v,r)+'</'+tag+'>').join('')+'</tr>';
   let table='<table>'+body(line,'th');i++;
   while((lines[i+1]||'').includes('|'))table+=body(lines[++i],'td');
   output.push(table+'</table>')
  }else if(/^#{1,5} /.test(line))output.push('<b>'+inline(line.replace(/^#+ /,''),r)+'</b>');
  else output.push(inline(line,r))
 }
 return output.join('<br>')
}


let mode='graph',app=0,d,n=0,max,rows,lock;
const savedTurns=data.sessions.map(session=>session.find(r=>r.title).id);
const tasks=data.sessions.slice(0,3).flat().filter(r=>r.title).sort((a,b)=>a.index-b.index);
const names=['直播课堂 · 在线讲义','跨境记账 App · 报销单','多语言文档站 · 网页与离线包','混合会话'];
/* apps.js */
/* graph.js */
window.drawSessionGraphs=renderGraph;
function answer(r){
 if(!r.a)return '本轮未交付回答。';
 const parts=r.a.split('\n'),start=parts.findIndex(l=>l.split(/[|｜]/).length>=9);
 const brief=start<1?r.a:parts.slice(0,start).join('\n').trim().replace(/(```[^\n]*|#+ .*依据.*|[*]*GitHub .*依据.*)$/i,'').trim();
 const displayed=new Set();
 const links=r.evidence.map(x=>{
  const key=x.repo+'#'+x.pr;
  if(displayed.has(key))return '';
  displayed.add(key);
  const prior=data.sessions[app].find(t=>t.project===r.project&&t.id<r.id&&t.answers?.[mode].evidence.some(y=>y.repo===x.repo&&y.pr===x.pr));
  const before=prior?.answers[mode].evidence.find(y=>y.repo===x.repo&&y.pr===x.pr);
  const title=prior?'<button type="button" data-return="'+prior.id+'">'+esc(prior.title)+' · 第 '+prior.id+' 轮</button>':'';
  const diff=!x.current?'<span class="versionDiff">现用版本未知</span>':before?.current&&x.current?'<span class="versionDiff">'+esc(before.current===x.current?x.current+' · 未变':before.current+' → '+x.current)+'</span>':'';
  const refs=sources(x).map(item=>{
   const title=['first','current'].includes(item.id)?item.sub+' '+item.name:item.name;
   return '<a href="'+esc(item.url)+'" target="_blank" rel="noopener noreferrer">'+esc(title)+'</a>';
  }).join('');
  return '<div class="upstream"><b>'+title+esc(x.repo)+diff+'</b>'+refs+'</div>';
 }).join('');
 const intro=(brief||r.a).split(/\n\s*\n/).filter(Boolean);
 if(/^#{1,5} [^\n]{1,20}$/.test(intro[0])&&intro.length>1)intro.shift();
 const selected=[intro[0]];
 if(intro[1]&&intro[0].length<180&&!/^(#|\|)/.test(intro[1])){
  selected.push(intro[1]);
  if(/[：:]$/.test(intro[1])&&intro[2])selected.push(intro[2])
 }
 const visible=selected.join('\n\n');
 return cited({...r,a:visible})+links+'<details><summary>查看完整回答、回归步骤与版本依据</summary>'+cited(r)+'</details>';
}
function select(turn,selected=app){
 app=selected;
 max=data.sessions[app].length;
 d={rows:data.sessions[app].map(r=>({...r,publication:true,keys:[],cited:[],refs:[],...r.answers?.[mode]}))};
 feed.innerHTML=d.rows.map(r=>'<article class="pair'+(r.title?'':' archive')+'"><div class="bubble user"><div class="who">'+esc(r.project)+' · 第 '+r.id+' 轮</div>'+esc(r.q)+(r.title?'<details><summary>查证要求</summary>'+esc(data.extra)+'</details>':'')+'</div>'+(r.title?'<div class="bubble agent"><div class="who">'+labels[mode]+' · 工具 '+r.calls+' 次 · 模型 '+r.steps+' 轮 · '+r.seconds.toFixed(1)+' 秒</div><div class="answer">'+answer(r)+'</div></div>':'<div class="bubble agent"><div class="who">GA · 共用回复</div>'+cited({...r,a:r.reply})+'</div>')+'</article>').join('');
 rows=[...feed.children];
 rows.forEach((a,j)=>a.onclick=e=>{if(!e.target.closest('a,details,button')&&!window.getSelection().toString())go(j+1)});
 n=0;
 el('seek').max=el('num').max=max;
 el('max').textContent=max;
 go(turn)
}
function navigate(r){
 const p=app;
 el('trialCount').textContent=app===3?'228 条共用回复，15 题分组查证':'76 条共用回复，5 题分组查证';
 $('.demo-head .tabs').innerHTML=names.map((name,i)=>'<button class="tab '+(p===i?'active':'')+'" data-app="'+i+'">'+esc(name)+' · '+data.sessions[i].length+' 轮</button>').join('');
 if(app===3){
  const questions=d.rows.filter(t=>t.title);
  const last=questions.slice().reverse().find(t=>t.id<=r.id);
  el('keys').innerHTML=btn(1,'会话开始')+'<select id="mixedTasks" aria-label="混合会话查证问题"><option value="">选择查证问题</option>'+
   questions.map(t=>'<option value="'+t.id+'">#'+t.id+' · '+esc(t.project+' · '+t.title)+'</option>').join('')+'</select>'+
   questions.slice(-3).map(t=>btn(t.id,t.project+'复核')).join('');
  el('mixedTasks').value=last?.id||'';
  el('mixedTasks').onchange=e=>{if(e.target.value)go(+e.target.value)};
  return
 }
 el('keys').innerHTML=btn(1,'开发目标')+tasks.filter(t=>t.project===r.project).map(t=>'<button class="'+(r.id===t.id?'on':'')+'" data-case="'+(t.index+1)+'">'+'<small>'+t.id+'</small> '+esc(t.title)+'</button>').join('');
}
function changeBudget(e){
 const limit=e.target.value;
 data=runs[limit];
 el('budget').value=el('resultBudget').value=limit;
 el('scoreRows').innerHTML=data.scoreRows;
 select(n)
}
el('budget').onchange=el('resultBudget').onchange=changeBudget;
el('mode').onchange=e=>{mode=e.target.value;select(n)};
el('demos').addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(b?.dataset.return)go(+b.dataset.return);
 if(b?.dataset.app!==undefined){
  const selected=+b.dataset.app;
  const turn=savedTurns[selected];
  history.replaceState(null,'','#app-'+(selected+1)+'-'+turn);
  select(turn,selected);
 }
 if(b?.dataset.case){
  go(tasks[+b.dataset.case-1].id);
  history.replaceState(null,'','#task-'+b.dataset.case)
 }
 if(b?.dataset.n&&b.closest('#keys'))go(+b.dataset.n)
});
function go(v,scroll=true){
 v=Math.max(1,Math.min(max,Math.round(v)));
 if(scroll){lock=1;feed.scrollTop+=rows[v-1].getBoundingClientRect().top-feed.getBoundingClientRect().top;requestAnimationFrame(()=>lock=0)}
 if(n===v)return;
 if(n && /^#(app-|task-)/.test(location.hash))history.replaceState(null,'','#app-'+(app+1)+'-'+v);
 if(n)rows[n-1].classList.remove('on');n=v;rows[n-1].classList.add('on');
 savedTurns[app]=n;
 $('#seek').value=$('#num').value=n;$('#prev').disabled=n===1;$('#next').disabled=n===max;
 $('#current').textContent='第 '+n+' / '+max+' 轮';
 navigate(d.rows[n-1]);
 document.querySelectorAll('.tools button[data-n]').forEach(b=>b.classList.toggle('on',+b.dataset.n===n));
 draw()
}
feed.onscroll=()=>{if(lock)return;let top=feed.getBoundingClientRect().top+24;const j=rows.findIndex(a=>a.getBoundingClientRect().bottom>top);go(j<0?max:j+1,false)};
$('#seek').oninput=e=>go(+e.target.value);
$('.jump').onsubmit=e=>{e.preventDefault();go(+$('#num').value)};
$('#prev').onclick=()=>go(n-1);$('#next').onclick=()=>go(n+1);$('#end').onclick=()=>go(max);

function draw(){
 el('graphPanel').hidden=mode==='plain';
 if(mode==='graph')renderGraph(d.rows.slice(0,n),d.rows[n-1]);
 else for(const id of ['kgMap','kgNav','kgCount'])el(id).replaceChildren()
}
function route(){
 const num=Number(location.hash.match(/^#task-(\d+)$/)?.[1]);
 const task=tasks[num-1];
 const match=location.hash.match(/^#app-([1234])-(\d+)$/);
 if(match)select(+match[2],+match[1]-1);
 else if(task||!n)select((task||tasks[0]).id,task?task.index%3:0);
 if(task||match)el('missionBar').scrollIntoView();
 else if(['#results','#live','#demos'].includes(location.hash))$(location.hash)?.scrollIntoView();
}
route();
window.addEventListener('hashchange',route);
let resizeTimer;
window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(mode!=='plain')draw()},100)})
})();
