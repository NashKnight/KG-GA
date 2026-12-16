const {JSDOM,VirtualConsole}=require('jsdom'),assert=require('node:assert/strict')
const html=require('fs').readFileSync(process.argv[2]||__dirname+'/../demo.html','utf8')
const errors=[],consoleSink=new VirtualConsole()
consoleSink.on('jsdomError',err=>errors.push(err.detail||err))
const dom=new JSDOM(html,{runScripts:'dangerously',pretendToBeVisual:true,url:'http://localhost:8793/',virtualConsole:consoleSink,beforeParse(w){
 w.fetch=async()=>({ok:true,json:async()=>({rows:[]})})
 w.HTMLElement.prototype.scrollIntoView=()=>{}
}})
const d=dom.window.document,id=x=>d.getElementById(x)
function check(){if(errors.length)throw errors[0]}
function change(k,v,event='change'){
 id(k).value=v
 id(k).dispatchEvent(new dom.window.Event(event))
 check()
}
check()
assert.equal(d.querySelectorAll('#results table').length,1)
assert.equal(d.querySelectorAll('#results tbody tr').length,10)
for(const limit of ['10','5']){
 change('resultBudget',limit)
 const rows=[...id('scoreRows').rows]
 assert.equal(rows[8].cells[0].textContent,'总计')
 assert(!id('scoreRows').textContent.includes('单项目合计'))
 for(const i of [0,1]){
  const metrics=r=>[...r.querySelector('small').textContent.split('/'),r.cells[r.cells.length-2].textContent,r.cells[r.cells.length-1].textContent].map(Number)
  const parts=[0,2,4,6].map(j=>metrics(rows[j+i]))
  assert.deepEqual(metrics(rows[8+i]),parts[0].map((_,k)=>parts.reduce((sum,v)=>sum+v[k],0)))
 }
}
assert.equal(d.querySelectorAll('#demos .tab').length,4)
assert(!id('intro'))
assert.deepEqual([...id('mode').options].map(o=>o.value),['graph','plain'])
assert.equal(d.querySelectorAll('.arch-grid .arch-svg').length,3)
assert.equal(d.querySelectorAll('#ontology svg').length,1)
const headings=[...d.querySelectorAll('#ontology svg text')].filter(t=>/^0[12]　/.test(t.textContent))
assert.equal(headings.length,2)
assert.equal(headings[0].getAttribute('x'),headings[1].getAttribute('x'))
assert(!/双图|仅项目图|仅仓库图/.test(html))
assert.equal(d.querySelector('.feed').closest('.board').nextElementSibling,id('prev').closest('.bar'))
assert.equal(id('end').closest('.bar').nextElementSibling,id('graphPanel'))
assert.equal(id('num').value,'13')
assert.equal(id('max').textContent,'81')
assert(!/棱镜|溪桥|春汛|工单|签字/.test(d.querySelector('main').textContent))
const projects=['直播课堂','记账 App','文档站']
const tab=i=>{d.querySelectorAll('.tab')[i].click();check()}
for(let i=0;i<3;i++){
 tab(i)
 assert.equal(+id('num').value,13)
 assert.equal(d.querySelectorAll('.feed article').length,81)
 assert.equal(d.querySelectorAll('.feed .agent').length,81)
 assert.equal(d.querySelectorAll('.feed .archive .agent').length,76)
 assert.equal(id('budget').value,'5')
 for(const a of d.querySelectorAll('.feed .archive .agent'))assert(a.textContent.length>10)
 change('seek',56,'input')
 const shared=d.querySelector('.feed .on .agent').textContent
 const score=id('scoreRows').textContent
 change('resultBudget','10')
 assert.equal(id('budget').value,'10')
 assert.notEqual(id('scoreRows').textContent,score)
 assert.equal(d.querySelector('.feed .on .agent').textContent,shared)
 change('budget','5')
 assert.equal(id('resultBudget').value,'5')
 assert.equal(id('scoreRows').textContent,score)
 assert.equal(d.querySelectorAll('#keys button').length,6)
 for(const head of d.querySelectorAll('.feed .user .who'))assert(head.textContent.startsWith(projects[i]))
 for(const [step,turn] of [13,27,40,54,81].entries()){
  d.querySelectorAll('#keys button')[step+1].click()
  check()
  assert.equal(+id('num').value,turn)
  assert(id('kgMap').querySelector('[data-type=project]'))
  assert(id('kgMap').querySelector('a[href*="/commit/"]'))
  const nodes=[...id('graphPanel').querySelectorAll('[data-node]')]
  assert(nodes.every(x=>+x.dataset.turn<=turn))
  assert(!id('graphPanel').textContent.includes('undefined'))
 }
 for(const mode of ['plain','graph']){
  change('mode',mode)
  for(const limit of ['10','5']){
   change('budget',limit)
   const titles=[...d.querySelectorAll('.feed article:not(.archive) .agent .who')]
   assert.equal(titles.length,5)
   for(const t of titles)assert(+t.textContent.match(/工具 (\d+) 次/)[1]<=+limit)
   assert.equal(d.querySelectorAll('.feed .agent').length,81)
  }
  assert.equal(+id('num').value,81)
  assert.equal(id('graphPanel').hidden,mode==='plain')
  assert.equal(Boolean(id('kgMap').querySelector('[data-type=project]')),mode==='graph')
  assert.equal(Boolean(id('kgMap').querySelector('[data-type=repo]')),mode==='graph')
 }
 const earlier=d.querySelector('.feed article:last-child [data-return]')
 assert(earlier)
 earlier.click()
 check()
 assert.equal(id('num').value,earlier.dataset.return)
 id('end').click()
 assert.equal(+id('num').value,81)
 change('seek',1,'input')
 assert(!id('kgMap').querySelector('[data-type=repo]'))
 id('end').click()
 assert.equal(+id('num').value,81)
 change('seek',20+i,'input')
}
for(let i=0;i<3;i++){
 tab(i)
 assert.equal(+id('num').value,20+i)
}
assert(!id('results').textContent.includes('延迟'))
assert.equal(d.querySelectorAll('#graphPanel svg').length,1)
assert.equal(d.querySelectorAll('#live svg').length,1)
assert(!id('liveCalls')&&!id('liveSources')&&!id('liveTags'))
tab(0)
change('seek',59,'input')
assert(id('kgMap').querySelector('[data-turn="59"][data-record]'))
id('kgNav').firstElementChild.click()
assert(!id('kgMap').querySelector('[data-turn="59"][data-record]'))
id('kgNav').lastElementChild.click()
assert(id('kgMap').querySelector('a[href*="/blob/"]'))
tab(3)
assert.equal(id('max').textContent,'243')
assert.equal(d.querySelectorAll('.feed article').length,243)
assert.equal(d.querySelectorAll('.feed .archive .agent').length,228)
assert.equal(id('mixedTasks').options.length,16)
for(const turn of [37,79,119,161,241,242,243]){
 change('mixedTasks',turn)
 assert.equal(+id('num').value,turn)
 assert([...id('kgMap').querySelectorAll('[data-turn]')].every(node=>+node.dataset.turn<=turn))
}
id('kgNav').firstElementChild.click()
assert(id('kgMap').textContent.includes('混合会话'))
for(const name of projects)assert(id('kgMap').textContent.includes(name))
for(const limit of ['10','5']){
 change('budget',limit)
 for(const mode of ['plain','graph']){
  change('mode',mode)
  assert.equal(id('graphPanel').hidden,mode==='plain')
  assert.equal(id('num').value,'243')
  assert.equal(d.querySelectorAll('.feed article:not(.archive)').length,15)
 }
}
const mock=[{id:1,q:'记住需求',project:'测试',facts:[{kind:'需求',project:'测试',quote:'记住需求'}]},
 {id:2,q:'这个仓库有修复吗',keys:['k'],cited:['k'],graphDocs:[{a:'org/demo',b:'17',rel:'Issue',url:'https://github.com/org/demo/issues/17'}]}]
let jumped
dom.window.drawSessionGraphs(mock,mock[1],{jump:turn=>jumped=turn})
assert(id('livekgMap').querySelector('[data-type=repo][href$="/issues/17"]'))
id('livekgMap').querySelector('[data-n="1"]').dispatchEvent(new dom.window.Event('click',{bubbles:true}))
assert.equal(jumped,1)
check()
console.log('3 single projects, 243-turn mixed replay, 2 budgets, 2 configurations and live graph passed')
setImmediate(()=>dom.window.close())
