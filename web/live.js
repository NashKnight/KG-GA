(()=>{
const el=id=>document.getElementById('live'+id);
const input=el('Input'),log=el('Log'),store='gakg-live-v1';
let sessions=[],sid,state={rows:[]},timer,selected=0,pending=false,epoch=0;
const examples=['我在做直播课堂，Jinja 负责异步渲染，Python-Markdown 处理讲义。依赖按 2024 年 10 月底的稳定版算，生产先冻结。','学生退出课堂后还有题库请求，外层流已经关闭。帮我从 GitHub 查到内部生成器清理的讨论、改动和测试，看看线上这版包含吗？','直播课堂的折叠练习嵌在 HTML 里，自定义插件先收到了结束标记。查一下 Python-Markdown 上游为什么会乱序。','把这两个问题放在一起，给我一份不改动生产的对照测试方案，附上游提交链接。'];
function button(parent,label,click){
 const b=document.createElement('button');b.textContent=label;b.onclick=click;parent.appendChild(b)
}
examples.forEach((q,i)=>button(el('Examples'),['在线讲义','退出后仍在取题','练习区乱序','联合验证'][i],()=>{input.value=q;input.focus()}));
function status(s,b=false){el('Status').textContent=s;el('Send').disabled=b;el('New').disabled=b;el('Clear').disabled=b||!state.rows.length;el('Archive').disabled=b}
function save(){try{localStorage.setItem(store,JSON.stringify(sessions))}catch{}}
function choose(id){
 clearTimeout(timer);epoch++;pending=false;selected=0;sid=id;state={rows:[]};
 sessions.sort((a,b)=>Number(b.id===id)-Number(a.id===id));save();
 el('Archive').innerHTML=sessions.map(s=>'<option value="'+s.id+'">'+esc(s.name)+'</option>').join('');
 log.innerHTML='';input.value='';drawLive();status('正在加载…',true);request()
}
function create(){
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
 sessions.unshift({id,name:'会话 '+(sessions.length+1)});choose(id)
}
function showLog(){
 const rows=state.rows;
 log.innerHTML=rows.length?'':'<div class="live-empty"><b>从一件正在做的事开始</b>可以直接输入你的项目，也可以依次点击下方示例。</div>';
 for(const r of rows){
 for(const [mine,txt] of [[true,r.q],[false,r.a||(state.busy&&r===rows.at(-1)?'正在生成回答…':'未收到模型答复，原话已保存。点击此处可重新填入。')]]){
 const box=document.createElement('div');box.className='live-msg'+(mine?' mine':'');box.dataset.id=r.id;
 const label=document.createElement('b');label.textContent=mine?'你 · 第 '+r.id+' 轮':'GA';box.append(label,document.createTextNode(txt));
 box.onclick=()=>{if(!mine&&!r.a&&!state.busy)input.value=r.q;selected=r.id;drawLive()};log.appendChild(box)
 }}
 log.scrollTop=log.scrollHeight
}
function drawLive(){
 const list=state.rows,r=list[selected-1]||list.at(-1);
 const prefix=r?list.slice(0,r.id):[];
 const maps=el('Maps');
 maps.hidden=!prefix.some(row=>row.decision||row.facts?.length||row.keys?.length);
 log.querySelectorAll('.live-msg.mine').forEach(a=>a.classList.toggle('chosen',+a.dataset.id===r?.id));
 if(maps.hidden){
  for(const key of ['kgMap','kgNav','kgCount'])el(key).replaceChildren()
 }else{
  const jump=id=>{selected=id;drawLive();log.querySelector('[data-id="'+id+'"]')?.scrollIntoView({block:'nearest'})};
  window.drawSessionGraphs(prefix,r,{jump})
 }
}
el('Clear').onclick=()=>{
 if(!pending&&!state.busy&&window.confirm('确定清空当前会话的全部问答、记忆和仓库证据吗？其他会话不受影响。此操作无法撤销。'))request('','clear')
};
async function request(q='',action=''){
 const key=epoch;pending=true;clearTimeout(timer);if(q||action)status(action?'清空中…':'写入记忆…',true);
 try{
 const res=await fetch('/api/live',{method:'POST',headers:{'Content-Type':'application/json','X-GA':'live'},body:JSON.stringify({sid,q,action})});
 if(key!==epoch)return;
 if(!res.ok)throw Error(res.status);
 const next=await res.json();if(key!==epoch)return;
 if(q||action){input.value='';selected=0}
 if(q||next.rows.at(-1)?.calls?.length!==state.rows.at(-1)?.calls?.length||!next.busy||!state.rows.length||next.rows.at(-1)?.sources?.length!==state.rows.at(-1)?.sources?.length){state=next;showLog();drawLive()}
 if(next.busy){status('已写入 · GA 思考中…',true);timer=setTimeout(()=>request(),1300)}
 else status(next.rows.at(-1)?.a===''?'模型未返回 · 可重试':'● 已连接')
 }catch(e){if(key!==epoch)return;if(action){status('清空失败，请重试');return}status('连接中断 · 正在重连',true);timer=setTimeout(()=>request(),4500)}
 finally{if(key===epoch)pending=false}
}
el('Form').onsubmit=e=>{e.preventDefault();if(input.value.trim()&&!pending&&!el('Send').disabled)request(input.value.trim())};
input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();el('Form').requestSubmit()}};
el('New').onclick=create;el('Archive').onchange=e=>choose(e.target.value);
try{sessions=JSON.parse(localStorage.getItem(store)||'[]').filter(x=>/^[a-f0-9]{32}$/.test(x.id))}catch{}
if(location.protocol==='file:'){el('Status').textContent='请通过本地预览服务打开';return}
if(sessions.length)choose(sessions[0].id);else create()
})();
