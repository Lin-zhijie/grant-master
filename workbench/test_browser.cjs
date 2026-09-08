/* 浏览器集成验收：使用独立 Chrome 配置，实际操作书架、编辑和阻塞回答。
 * 参数：Playwright 模块目录、connection.json、截图目录；服务须已启动。
 * 只创建 browser-check 前缀的验收项目，结束后从书架移除并保留磁盘证据。
 */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {spawn}=require('node:child_process');
const {chromium}=require(process.argv[2]||'playwright');
const connection=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const output=process.argv[4];
const report='# 浏览器验收报告\n\n## 真实文件\n\n'+('这是用于验证浏览器显示与文件一致性的测试内容，不作为实际研究结论。\n'.repeat(6));
async function command(project,action,value={}){
  const response=await fetch(connection.url+'/api/action',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+connection.token},body:JSON.stringify({project,action,value})});
  const result=await response.json();assert.ok(response.ok,result.error);return result.result;
}
async function context(id){return (await fetch(connection.url+'/api/context?project='+id)).json();}
(async()=>{
  const browser=await chromium.launch({headless:true,channel:'chrome'});
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let id,waiting;
  try{
    await page.goto(connection.url);
    // 首次进入先说明 Codex 分工，确认后才能操作书架。
    await page.getByRole('heading',{name:'依赖 Codex，请配合 Codex 一起使用',exact:true}).waitFor();
    await page.getByRole('button',{name:'我知道了，进入工作台',exact:true}).click();
    await page.getByRole('heading',{name:'项目书架',exact:true}).waitFor();
    assert.equal(await page.locator('.stage-nav').count(),0);
    await page.getByRole('button',{name:'＋ 新建项目',exact:true}).click();
    await page.locator('#project-name').fill('browser-check-'+Date.now());
    await page.getByRole('button',{name:'创建项目 →'}).click();
    await page.locator('#topic').waitFor();
    id=new URL(page.url()).hash.slice(1).split('/')[0];
    // 空白输入基准为 null。外部保存之后，网页不得借用新版本覆盖。
    await page.locator('#topic').fill('网页中尚未保存的研究范围与验证条件。');
    await command(id,'brief',{body:'GPT 提供的研究目标与关键条件，需要保留。',base_revision:null});
    await page.waitForTimeout(1400);
    await page.getByRole('button',{name:'保存课题说明',exact:true}).click();
    await page.getByRole('status').filter({hasText:'课题已变化'}).waitFor();
    let state=await context(id);assert.ok(state.topicRevision);
    await page.locator('[data-action="latestTopic"]').click();
    await page.locator('[data-action="rebaseTopic"]').click();
    await page.locator('#topic').fill('已合并 GPT 条件与人工研究目标，先完成小规模验证。');
    await page.getByRole('button',{name:'保存课题说明',exact:true}).click();
    await page.getByRole('status').filter({hasText:'课题说明已保存'}).waitFor();
    await page.locator('#dialog [data-close]').click();
    const d=await command(id,'publish',{id:'preparation',stage:0,title:'首轮理解',body:report,base_revision:null});
    await page.locator('[data-tab="preparation"]').first().click();
    await page.getByRole('heading',{name:'浏览器验收报告',exact:true}).waitFor();
    await page.locator('[data-action="edit"]').click();
    await page.locator('#markdown-editor').fill(report+'\n人工编辑必须保留。');
    await command(id,'publish',{id:'preparation',stage:0,body:report+'\nGPT 外部更新。',base_revision:d.revision});
    await page.waitForTimeout(1400);
    assert.ok((await page.locator('#markdown-editor').inputValue()).includes('人工编辑必须保留'));
    await page.locator('[data-action="saveDoc"]').click();
    await page.getByRole('status').filter({hasText:'文档已变化'}).waitFor();
    await page.locator('[data-action="latest"]').first().click();
    await page.locator('[data-action="rebase"]').click();
    await page.locator('#markdown-editor').fill(report+'\nGPT 外部更新。\n人工编辑必须保留。');
    await page.locator('[data-action="saveDoc"]').click();
    await page.getByRole('status').filter({hasText:'Markdown 已保存'}).waitFor();
    await page.locator('#dialog [data-close]').click();
    await page.locator('[data-action="edit"]').click();
    await page.locator('[data-action="edit"]').click();
    await page.locator('#markdown-editor').fill(report+'提交中的版本。');
    let release,acknowledge;
    const gate=new Promise(resolve=>release=resolve),received=new Promise(resolve=>acknowledge=resolve);
    // 保存已落盘但回包尚未到达时，模拟继续输入与另一个 GPT 发布。
    await page.route('**/api/action',async route=>{
      const body=route.request().postDataJSON();
      if(body.action!=='publish'){await route.continue();return;}
      const response=await route.fetch();const data=await response.json();
      acknowledge(data.result.revision);await gate;await route.fulfill({response});
    },{times:1});
    await page.locator('[data-action="saveDoc"]').click();
    const submittedRevision=await received;
    await page.locator('#markdown-editor').fill(report+'提交后继续输入的内容。');
    await command(id,'publish',{id:'preparation',stage:0,body:report+'保存回包期间 GPT 更新。',base_revision:submittedRevision});
    release();
    await page.getByRole('status').filter({hasText:'后续输入仍保留'}).waitFor();
    await page.locator('[data-action="saveDoc"]').click();
    await page.getByRole('status').filter({hasText:'文档已变化'}).waitFor();
    await page.locator('[data-action="discard"]').click();
    await page.locator('[data-action="edit"]').click();
    const qfile=path.join(output,'browser-question.json');
    fs.mkdirSync(output,{recursive:true});
    fs.writeFileSync(qfile,JSON.stringify({id:'browser-q-'+Date.now(),title:'浏览器验收：选择后继续',options:['继续小规模验证','补充资料']}));
    waiting=spawn('python',[path.join(__dirname,'gm.py'),'--connection',process.argv[3],'ask','--project',id,'--json',qfile,'--wait'],{windowsHide:true});
    let answer='';waiting.stdout.on('data',d=>answer+=d.toString());
    const exited=new Promise(resolve=>waiting.once('exit',resolve));
    await page.locator('#events-dialog[open]').waitFor();
    assert.equal(waiting.exitCode,null);
    await page.getByRole('radio',{name:'继续小规模验证',exact:true}).check();
    await page.locator('textarea[name="text"]').fill('这是浏览器实际提交的回答。');
    await page.getByRole('button',{name:'提交并继续',exact:true}).click();
    assert.equal(await exited,0);
    assert.deepEqual(JSON.parse(answer).answer.choices,['继续小规模验证']);
    await page.getByRole('button',{name:'折叠挂起',exact:true}).click();
    await page.screenshot({path:path.join(output,'workspace.png'),fullPage:true});
    if(process.argv[5]){
      await command(id,'publish',{id:'actual-pdf',stage:1,title:'Harmonic PDF',path:'literature/harmonic.pdf',source:process.argv[5],base_revision:null});
      await command(id,'paper',{id:'actual-paper',title:'Harmonic',reportId:'harmonic-reading',pdfId:'actual-pdf'});
      await page.waitForTimeout(1200);
      await page.locator('[data-stage="1"]').click();
      await page.getByRole('heading',{name:'Harmonic',exact:true}).last().waitFor();
      const object=page.locator('iframe.pdf-viewer');await object.waitFor();
      const frame=page.frameLocator('iframe.pdf-viewer');
      await frame.getByRole('status').filter({hasText:'第 1 页已载入'}).waitFor();
      const pdfURL=new URL(await object.getAttribute('src'),connection.url).searchParams.get('url');
      const response=await fetch(new URL(pdfURL,connection.url));
      assert.equal(response.headers.get('content-type'),'application/pdf');
      assert.ok((await response.arrayBuffer()).byteLength>100000);
      await frame.getByRole('button',{name:'下一页',exact:true}).click();
      await frame.getByRole('status').filter({hasText:'第 2 页已载入'}).waitFor();
      await page.screenshot({path:path.join(output,'pdf.png'),fullPage:true});
    }
    assert.deepEqual(errors,[]);
    await command(id,'archive');
    await page.goto(connection.url);
    await page.locator('[data-shelf="archived"]').click();
    await page.getByRole('heading',{name:/browser-check-/}).waitFor();
    await command(id,'archive');await command(id,'delete');
    console.log('PASS: shelf, create, null-base conflict, Markdown conflict/merge, SSE, real CLI wait + browser answer, archive, remove, no JS errors');
  }finally{
    if(waiting&&waiting.exitCode===null)waiting.kill();
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
