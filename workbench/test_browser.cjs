/* 浏览器验收：统一修改入口、目录预算、固定检索、连续 PDF 和人工编辑。 */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.argv[2]||'playwright');
const c=JSON.parse(fs.readFileSync(process.argv[3],'utf8')),output=process.argv[4],linux=process.argv[5];
async function get(route){const r=await fetch(c.url+route,{headers:{Authorization:'Bearer '+c.token}});return r.json();}
async function action(project,action,value={}){const r=await fetch(c.url+'/api/action',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+c.token},body:JSON.stringify({project,action,value})});const v=await r.json();assert.ok(r.ok,v.error);return v.result;}
async function readChanges(id){let r;do{r=await get('/api/changes?project='+id);await action(id,'read-changes',{receipt:r.receipt});}while(r.more);}
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true}),page=await browser.newPage({viewport:{width:1440,height:1000},permissions:['clipboard-read','clipboard-write']}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const closeSaved=async()=>{await page.locator('#prompt-toast:not([hidden])').waitFor();await page.getByText('Prompt 已自动复制', {exact:false}).waitFor();assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/最新.*修改/);assert.equal(await page.locator('#save-dialog').count(),0);assert.equal(await page.locator('#toast').count(),0);assert.equal(await page.locator('#prompt-toast:not([hidden])').count(),1);await page.locator('[data-prompt-close]').click();};
 try{
  await page.goto(c.url);await page.getByRole('button',{name:'我知道了，进入工作台'}).click();
  assert.equal(await page.locator('.project-progress').count(),0);assert.equal(await page.locator('[data-action=guide]').count(),1);
  await page.locator('[data-action=guide]').click();await closeSaved();assert.equal(await page.locator('dialog[open]').count(),0);
  await page.locator('[data-action=open][data-value=demo]').click();
  await page.locator('[data-action=guide]').click();await closeSaved();
  // 剪贴板权限拒绝时只显示浮层，文本与重试入口仍然可用。
  await page.evaluate(()=>{window.realWrite=navigator.clipboard.writeText.bind(navigator.clipboard);navigator.clipboard.writeText=()=>Promise.reject(new Error('denied'));});
  await page.locator('[data-action=guide]').click();await page.getByText('浏览器未允许自动复制。',{exact:false}).waitFor();assert.equal(await page.locator('dialog[open]').count(),0);assert.match(await page.locator('#prompt-toast textarea').inputValue(),/最新修改记录/);
  await page.evaluate(()=>navigator.clipboard.writeText=window.realWrite);await page.locator('[data-prompt-copy]').click();await closeSaved();
  for(let n=0;n<5;n++){await page.locator(`[data-stage="${n}"]`).click();assert.equal(await page.locator('.handoff-panel,.step-line,.progress-context').count(),0);assert.equal(await page.locator('[data-action=guide]').count(),1);}
  await page.locator('[data-stage="1"]').click();
  assert.equal(await page.locator('[data-research-method],.method-compact').count(),0);
  const pdf=page.frameLocator('iframe.pdf-viewer');await pdf.locator('.pdf-page canvas').first().waitFor({timeout:30000});assert.ok(await pdf.locator('.pdf-page').count()>2);
  await page.evaluate(()=>window.scrollTo(0,0));await pdf.locator('#next').evaluate(el=>el.click());await pdf.locator('.pdf-page[data-page="2"] canvas').waitFor();assert.ok(await pdf.locator('canvas').count()>=2);assert.equal(await page.evaluate(()=>window.scrollY),0);
  await page.screenshot({path:path.join(output,'文献连续阅读.png')});
  await page.locator('[data-action=home]').click();await page.locator('[data-action=newProject]').first().click();
  await page.locator('#project-name').fill('用户修改浏览器验收');await page.locator('[name=target]').fill('12000');await page.locator('[data-section-title]').first().fill('研究背景');await page.getByRole('button',{name:'创建项目 →',exact:true}).click();await page.waitForURL(/#.+\/0\/brief/);await closeSaved();
  const id=page.url().split('#')[1].split('/')[0];
  let p=(await get('/api/state')).projects.find(p=>p.id===id);assert.equal(p.wordTarget,12000);assert.equal(p.allocations[0].title,'研究背景');
  await page.locator('#topic').fill('研究多租户网络隔离机制，按目标总字数规划前期调研和系统方案。');await page.getByRole('button',{name:'保存课题说明',exact:true}).click();await page.locator('#prompt-toast:not([hidden])').waitFor();assert.match(await page.locator('#prompt-toast textarea').inputValue(),/最新课题说明/);await closeSaved();
  await page.locator('[data-action=history]').click();await page.locator('.change-entry').first().waitFor();assert.equal(await page.locator('.change-entry').count(),2);await page.locator('.change-entry summary').first().click();await page.locator('#dialog [data-close]').click();
  await page.locator('[data-stage="3"]').click();await page.locator('.stage-tabs [data-tab=allocation]').click();
  await page.locator('[data-section-ratio]').first().fill('50');assert.match(await page.locator('[data-unallocated]').textContent(),/超出/);assert.equal(await page.locator('[name=target]').evaluate(el=>el.checkValidity()),false);
  await page.locator('[data-section-ratio]').first().fill('20');assert.match(await page.locator('[data-unallocated]').textContent(),/未分配 1200 字/);
  await page.getByRole('button',{name:'保存目录与字数规划'}).click();await page.locator('#prompt-toast:not([hidden])').waitFor();assert.match(await page.locator('#prompt-toast textarea').inputValue(),/最新修改为依据/);await closeSaved();
  p=(await get('/api/state')).projects.find(p=>p.id===id);assert.equal(p.outlineStatus.unallocated,1200);
  await page.locator('[data-budget-add]').click();await page.locator('[data-section-title]').last().fill('补充说明');await page.locator('[data-section-ratio]').last().fill('10');await page.getByRole('button',{name:'保存目录与字数规划'}).click();await closeSaved();
  await page.locator('.stage-tabs [data-tab=outline]').click();assert.equal(await page.locator('[data-action=outlinePrompt]').count(),0);assert.deepEqual(await page.locator('.stage-tabs button').allTextContents(),['字数规划','完整大纲','单元规划']);await page.screenshot({path:path.join(output,'大纲页面.png')});
  await page.locator('[data-action=home]').click();await page.locator(`[data-action=open][data-value="${id}"]`).click();await page.waitForURL(new RegExp('#'+id+'/3/outline')); // 恢复浏览位置，不跟随验证状态跳阶段。
  await readChanges(id);
  const body='# 首轮分析\n\n'+Array.from({length:35},(_,i)=>`## 分析 ${i}\n\n已有条件、研究证据与假设分别说明。`).join('\n\n');await action(id,'publish',{id:'preparation',stage:0,title:'首轮分析',body});
  await page.locator('[data-stage="0"]').click();await page.locator('.stage-tabs [data-tab=preparation]').click();await page.getByRole('button',{name:'编辑 Markdown',exact:true}).click();await page.locator('#markdown-editor').fill(body+'\n\n人工保存修改');await page.getByRole('button',{name:'保存文档',exact:true}).click();await closeSaved();
  await page.locator('#markdown-editor').waitFor({state:'detached'});await page.locator('[data-action=history]').click();await page.locator('.change-entry').first().waitFor();assert.ok(await page.locator('.change-entry').count()>=5);await page.locator('#dialog [data-close]').click();
  await page.locator('[data-stage="3"]').click();await page.locator('.stage-tabs [data-tab=allocation]').click();await page.screenshot({path:path.join(output,'目录与预算.png')});
  // 返回浮层不阻塞真实 AI 待办，提交仍保存并可由 AI 接收。
  await page.locator('[data-action=guide]').click();await page.getByText('Prompt 已自动复制',{exact:false}).waitFor();
  const qid='prompt-inbox-'+id;await action(id,'ask',{id:qid,title:'保留研究边界吗？',options:['保留','调整']});
  await page.locator('#events-dialog[open]').waitFor();await page.locator('#events-dialog input[value="保留"]').check();await page.getByRole('button',{name:'提交并继续',exact:true}).click();
  await page.locator('.event-result').waitFor();const answered=(await get('/api/context?project='+id)).responses.find(q=>q.id===qid);assert.equal(answered.status,'answered');
  assert.deepEqual(errors,[]);console.log('PASS: 自动复制/浮层/失败重试/待办提交、无进度条、统一入口/保存提示/历史、新建预算、超量拒绝、未分配、增改目录、恢复路由、标题下固定检索与目录选择、连续 PDF、Markdown 保存');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
