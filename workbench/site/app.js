/* 前端控制：同源本地保存、阶段路由、资料选择与不会随切页丢失的编辑草稿。 */
(async function(){
  'use strict';
  const C=window.Journey,V=window.JourneyViews,h=V.h,B=window.BudgetEditor;
  let state=null,busy=false,picker=null,deleteId='',locationProject=null;
  const app=document.getElementById('app'),dialog=document.getElementById('dialog'),eventDialog=document.getElementById('events-dialog');
  const eventUi={selected:'',tab:'pending',seen:[],drafts:{}};
  try{Object.assign(eventUi,JSON.parse(localStorage.getItem('grant-master-events')||'{}'));}catch(_){/* 离线草稿仍保留在内存。 */}
  const ui={projectId:'',stage:0,tab:'brief',archived:false,paperId:'',paperMode:'pdf',editId:'',docId:'',drafts:{},draftBases:{},briefDrafts:{},briefBases:{},allocationDrafts:{},workspaceRoot:''};
  try{Object.assign(ui,JSON.parse(localStorage.getItem('grant-master-edit-drafts')||'{}'));}catch(_){/* 存储不可用时仍保留本页内存草稿。 */}
  const active=()=>state?.projects.find(p=>p.id===ui.projectId);
  function notify(message,error=false){
    // 保存反馈与指令属于同一次操作，共用浮层；复制失败的文本也必须保留。
    const toast=document.getElementById('prompt-toast');
    if(!error&&(savedQueue.length||!toast.hidden&&toast.dataset.kind==='prompt')){
      const status=toast.querySelector('[role=status]');
      if(status&&!status.textContent.includes(message))status.textContent+=' '+message;
      return;
    }
    void showPrompt(error?'操作失败':'提示',message,false);
  }

  async function request(url,options={}){const response=await fetch(url,options);const data=await response.json();if(!response.ok)throw Error(data.error||'本地服务暂时不可用。');return data;}
  function rememberDrafts(){try{localStorage.setItem('grant-master-edit-drafts',JSON.stringify({drafts:ui.drafts,draftBases:ui.draftBases,briefDrafts:ui.briefDrafts,briefBases:ui.briefBases,allocationDrafts:ui.allocationDrafts}));}catch(_){notify('编辑内容暂留在页面，请及时保存或下载。',true);}}
  function growEditor(){const editor=document.getElementById('markdown-editor');if(editor){editor.style.height='auto';editor.style.height=Math.max(640,editor.scrollHeight+8)+'px';}}
  function render(){
    const p=active();document.title=p?`${C.stages[ui.stage].name} · ${p.name}`:'Grant Master · 项目书架';
    app.innerHTML=p?V.workspace(p,ui):V.shelf(state,ui);growEditor();syncInbox(false);
  }
  function parseRoute(){
    const [id,step,tab,asset]=location.hash.slice(1).split('/');
    if(!state.projects.some(p=>p.id===id)){ui.projectId='';render();return;}
    ui.projectId=id;ui.stage=Math.min(4,Math.max(0,Number(step)||0));
    ui.docId=asset&&C.doc(active(),asset)?asset:'';
    ui.tab=C.stages[ui.stage].tabs.some(t=>t[0]===tab)?tab:C.stages[ui.stage].tabs[0][0];try{localStorage.setItem('gm-last-route:'+id,`${id}/${ui.stage}/${ui.tab}`);}catch{}render();
  }
  function route(stage,tab){ui.editId='';ui.docId='';location.hash=`${ui.projectId}/${stage}/${tab||C.stages[stage].tabs[0][0]}`;}
  function openProject(id){ui.paperId='';ui.editId='';ui.docId='';let saved;try{saved=localStorage.getItem('gm-last-route:'+id);}catch{}location.hash=saved||`${id}/0/brief`;}
  // 只有服务确认保存后才替换持久状态；冲突或失败时原表单/编辑内容仍留在页面。
  async function mutate(type,value,projectId){
    const response=await request('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:projectId,action:type,value})});
    if(response.savedChange)queueSaved(response.savedChange);
    return response;
  }
  async function commit(actions,projectId=ui.projectId){
    if(busy)throw Error('上一项操作正在保存，请稍候。');
    busy=true;document.body.classList.add('saving');
    let result;
    try{
      for(const a of Array.isArray(actions)?actions:[actions]){
        const p=state.projects.find(x=>x.id===projectId),v=a.value;
        let type=a.type,value=v||{};
        if(type==='brief')value={body:v,base_revision:ui.briefBases[p.id]!==undefined?ui.briefBases[p.id]:(p.topicRevision??null)};
        if(type==='saveDoc'){const d=C.doc(p,v.id);type='publish';value={id:d.id,stage:d.stage,body:v.body,base_revision:ui.draftBases[p.id+':'+d.id]??d.revision};}
        if(type==='allocate')value={target:Number(v.target),allocations:v.allocations};
        if(['archive','delete'].includes(type))value={};
        if(['removeReference','removePaper','checkReview'].includes(type))value={id:v};
        if(type==='references'){for(const file of v)await mutate('reference',{path:file.path},projectId);continue;}
        if(type==='addPapers'||type==='attachPdf'){
          const files=type==='addPapers'?v:[{path:v.path,id:v.paperId}];
          for(const f of files){
            const pdfId='pdf-'+crypto.randomUUID();
            await mutate('publish',{id:pdfId,title:f.name||f.path.split('/').pop(),stage:1,path:'literature/'+pdfId+'.pdf',source:f.path,base_revision:null},projectId);
            const paper=p.papers.find(x=>x.id===f.id);
            await mutate('paper',{...(paper||{}),id:f.id,title:paper?.title||f.name,reportId:paper?.reportId||'reading-'+f.id,pdfId,status:'待读'},projectId);
          }continue;
        }
        result=await mutate(type,value,projectId);
      }
      state=await request('/api/state');return result?.result;
    }finally{busy=false;document.body.classList.remove('saving');}
  }
  function openDialog(title,content,cls=''){
    dialog.className=cls;dialog.innerHTML=`<header class="dialog-header"><h2>${h(title)}</h2><button class="icon-button" data-close aria-label="关闭">×</button></header><div class="dialog-content">${content}</div>`;
    if(!dialog.open)dialog.showModal();
  }
  // 每个标签页会话提示一次；刷新保留确认，新会话重新说明与 Codex 的分工。
  function showCodexNotice(){
    try{if(sessionStorage.getItem('grant-master-codex-notice')==='shown')return;}catch(_){/* 存储受限时仍展示提示。 */}
    openDialog('依赖 Codex，请配合 Codex 一起使用',`<p><strong>主流程在 Codex 的 AI 对话框中进行。</strong></p><p>网页只作为报告展示、资料编辑和辅助交互。需要开始或继续研究时，请回到 Codex 对话框发送指令。</p><p>AI 正在等待时，在网页提交待办即可继续；AI 已停止时，回答仍会保存，请回到 Codex 发送“继续”。</p><div class="dialog-actions"><button class="button primary" data-close>我知道了，进入工作台</button></div>`);
    try{sessionStorage.setItem('grant-master-codex-notice','shown');}catch(_){/* 不影响工作台使用；下次载入可能再次提示。 */}
  }
  // 独立事件弹窗不随页面渲染销毁；挂起、切页、刷新均保留输入。
  function rememberEvents(){try{localStorage.setItem('grant-master-events',JSON.stringify(eventUi));}catch(_){notify('待办草稿暂存在当前页面，请及时提交。',true);}}
  const allEvents=()=>state.questions.filter(q=>!q.project||state.projects.some(p=>p.id===q.project));
  const optionsOf=q=>q.options.map(o=>typeof o==='string'?{id:o,label:o,description:''}:o);
  const eventStatus=q=>({pending:'待处理',answered:q.receivedAt||q.consumed?'Codex 会话已经收到':'已提交，等待 Codex 接收',rejected:q.receivedAt||q.consumed?'Codex 会话已经收到（已拒绝）':'已拒绝，等待 Codex 接收',cancelled:'已撤销',superseded:'依据已变化，待 AI 重新判断'}[q.status]||q.status);
  function foldInbox(){eventUi.seen=[...new Set([...eventUi.seen,...allEvents().filter(q=>q.status==='pending').map(q=>q.id)])];rememberEvents();eventDialog.close();}
  function showChat(){if(dialog.open)return;renderInbox();if(!eventDialog.open)eventDialog.showModal();}
  function syncInbox(auto=true){
    if(!state)return;
    const pauseControl=document.querySelector('[data-pause-control]');if(pauseControl)pauseControl.hidden=!['waiting','running'].includes(active()?.status);
    const pending=allEvents().filter(q=>q.status==='pending');
    document.querySelectorAll('.inbox-button').forEach(button=>{const badge=button.querySelector('.inbox-badge');badge.hidden=!pending.length;badge.textContent=pending.length;button.setAttribute('aria-label',`AI 待办，${pending.length} 项待处理`);});
    if(eventDialog.open){renderInbox();return;}
    const fresh=pending.find(q=>!eventUi.seen.includes(q.id));
    if(auto&&fresh&&!dialog.open){eventUi.selected=fresh.id;eventUi.tab='pending';showChat();}
  }
  function renderInbox(){
    const events=allEvents(),pending=events.filter(q=>q.status==='pending'),history=events.filter(q=>q.status!=='pending');
    const rows=eventUi.tab==='history'?history:pending;
    let q=rows.find(q=>q.id===eventUi.selected)||rows[0];eventUi.selected=q?.id||'';
    if(!eventDialog.querySelector('.event-layout'))eventDialog.innerHTML=`<header class="dialog-header"><h2>AI 待办中心</h2><button class="button" data-event-fold>折叠挂起</button></header><div class="event-tabs"></div><div class="event-layout"><nav class="event-list" aria-label="事件列表"></nav><section class="event-detail"></section></div>`;
    eventDialog.querySelector('.event-tabs').innerHTML=`<button class="button ${eventUi.tab==='pending'?'active':''}" data-event-tab="pending">待处理 (${pending.length})</button><button class="button ${eventUi.tab==='history'?'active':''}" data-event-tab="history">历史事件 (${history.length})</button><span>挂起不会取消；停止 AI 后仍可提交</span>`;
    eventDialog.querySelector('.event-list').innerHTML=rows.map(x=>`<button class="event-row ${x.id===q?.id?'selected':''}" data-event-id="${h(x.id)}"><small>${h(state.projects.find(p=>p.id===x.project)?.name||'选择研究项目')}</small><b>${h(x.title)}</b><small>${h(eventStatus(x))}</small></button>`).join('')||'<p>暂无事件</p>';
    const detail=eventDialog.querySelector('.event-detail'),signature=JSON.stringify(q||null);
    // 新事件只刷新列表，不能把当前表单的光标和输入重建掉。
    if(detail.dataset.signature!==signature){
      detail.dataset.signature=signature;
      const draft=q?(eventUi.drafts[q.id]||{}):{},p=q&&state.projects.find(p=>p.id===q.project);
      detail.innerHTML=q?`<p class="event-meta">${h(p?.name||'工作台')} · ${q.stage===null?'启动':C.stages[q.stage]?.name||''} · ${new Date(q.created*1000).toLocaleString()}</p><h3>${h(q.title)}</h3><p class="event-explanation">${h(q.explanation||'请根据当前资料表达你的判断；也可以提出其他意见或明确拒绝。')}</p>${q.context?`<section class="event-context"><b>背景与相关事项</b><p>${h(q.context)}</p></section>`:''}${Object.keys(q.dependencies||{}).length?`<div class="event-assets">${Object.keys(q.dependencies).map(id=>`<button class="button" data-event-asset="${h(id)}">查看 ${h(C.doc(p,id)?.title||'课题说明')}</button>`).join('')}</div>`:''}${q.status==='pending'?`<form data-event-answer="${h(q.id)}" data-event-revision="${h(q.eventRevision||'')}" data-form-revision="${h(q.formRevision||'')}">${q.kind==='form'?q.form==='project'?`<label>选择已有项目<select name="project"><option value="">请选择项目</option>${state.projects.filter(p=>!p.archived).map(p=>`<option value="${h(p.id)}" ${draft.project===p.id?'selected':''}>${h(p.name)}</option>`).join('')}</select></label><button type="button" class="button" data-event-create>新建项目后回来提交</button>`:`<p class="small-note">先前往对应页面填写并保存，然后回到右上角待办提交。仅保存文件不会解除等待。</p><button type="button" class="button" data-event-form>前往填写 / 查看已保存内容</button>`:''}<fieldset class="event-options"><legend>${q.selection==='multiple'?'可选择多项，也可另写意见':'选择一项，或直接填写自己的意见'}</legend>${optionsOf(q).map(o=>`<label class="event-option"><input type="${q.selection==='multiple'?'checkbox':'radio'}" name="choices" value="${h(o.id)}" ${(draft.choices||[]).includes(o.id)?'checked':''}><span><b>${h(o.label)}</b>${o.description?`<small>${h(o.description)}</small>`:''}</span></label>`).join('')}</fieldset><label>自己的意见 / 补充说明<textarea name="text" placeholder="可以补充、提出其他方案，或说明拒绝原因。">${h(draft.text||'')}</textarea></label><div class="event-actions"><button type="submit" name="disposition" value="submit" class="button primary">提交并继续</button><button type="submit" name="disposition" value="reject" class="button danger">明确拒绝</button><button type="button" class="button" data-event-fold>稍后处理</button></div><p class="small-note">提交后响应持久保存，等待中的 Codex 会话自动接收。</p></form>`:`<section class="event-result"><b>${h(eventStatus(q))}</b>${q.answer?`<p>${h((q.answer.choices||[q.answer.choice].filter(Boolean)).map(id=>optionsOf(q).find(o=>o.id===id)?.label||id).join('；'))}</p><p>${h(q.answer.text||'')}</p><small>提交于 ${new Date(q.answered*1000).toLocaleString()}</small>`:''}${q.basisChanged?'<p>回答对应的资料后来发生变化，AI 恢复时需要重新核对。</p>':''}${q.resolution?`<p>AI 处理记录：${h(q.resolution)}</p><small>${new Date(q.consumedAt*1000).toLocaleString()}</small>`:''}</section>`}`:'<p class="quiet-empty">目前没有待处理事项。需要继续研究时，请使用页面中的 Prompt 示例回到 GPT。</p>';
    }
    eventUi.seen=[...new Set([...eventUi.seen,...pending.map(q=>q.id)])];rememberEvents();
  }
  // 返回指令使用独立浮层，不抢占编辑或 AI 待办；复制受限时保留可选中文本。
  const promptToast=document.getElementById('prompt-toast');let savedQueue=[];
  async function showPrompt(title,text,copyToClipboard=true){
    clearTimeout(showPrompt.timer);
    promptToast.classList.remove('fading');promptToast.hidden=false;promptToast.dataset.kind=copyToClipboard?'prompt':'message';
    promptToast.innerHTML=`<button class="icon-button" data-prompt-close aria-label="关闭指令提示">×</button><strong>${h(title)}</strong><p role="status">${copyToClipboard?'正在复制返回 Codex 的指令……':h(text)}</p>${copyToClipboard?`<details><summary>查看指令</summary><textarea class="prompt-fallback" readonly aria-label="返回 Codex 的指令">${h(text)}</textarea></details><button class="button" data-prompt-copy>重新复制</button>`:''}`;
    promptToast.querySelector('[data-prompt-close]').onclick=()=>{clearTimeout(showPrompt.timer);promptToast.hidden=true;};
    if(!copyToClipboard){showPrompt.timer=setTimeout(()=>promptToast.classList.add('fading'),3000);return;}
    const field=promptToast.querySelector('textarea');
    async function copy(){
      try{
        await navigator.clipboard.writeText(text);
        if(!field.isConnected)return;
        promptToast.querySelector('[role=status]').textContent='Prompt 已自动复制，请回到 Codex 对话框粘贴并发送。AI 正在等待表单时，请提交右上角待办。';
        promptToast.querySelector('details').open=false;
        showPrompt.timer=setTimeout(()=>promptToast.classList.add('fading'),3000);
      }catch(_){
        if(!field.isConnected)return;
        promptToast.querySelector('[role=status]').textContent='浏览器未允许自动复制。请点击重新复制，或复制下面的指令后回到 Codex。';
        promptToast.querySelector('details').open=true;
      }
    }
    promptToast.querySelector('[data-prompt-copy]').onclick=()=>{clearTimeout(showPrompt.timer);void copy();};
    await copy();
  }
  // 淡出完成后移出交互区域；新提示清除 fading 即可重新计时。
  promptToast.addEventListener('animationend',event=>{if(event.animationName==='prompt-fade'&&promptToast.classList.contains('fading'))promptToast.hidden=true;});
  function guide(){return showPrompt('回到 GPT，响应最新修改',C.prompt(active()));}
  function queueSaved(item){
    savedQueue.push(item);clearTimeout(queueSaved.timer);
    queueSaved.timer=setTimeout(()=>{
      const rows=savedQueue.splice(0),projects=[...new Set(rows.map(r=>r.project))];
      const text=projects.map(id=>{const items=rows.filter(r=>r.project===id),last=items.at(-1);return C.prompt({id,name:last.name})+'\n'+[...new Set(items.map(r=>r.prompt))].join('\n');}).join('\n\n');
      void showPrompt(rows.length>1?`已保存 ${rows.length} 项修改`:rows[0].title,text);
    },150);
  }
  async function showHistory(projectId=ui.projectId,after=0){
    if(!projectId){openDialog('用户修改记录',`<p>请选择项目查看保存记录。</p>${state.projects.map(p=>V.button(p.name,'projectHistory',p.id)).join('')}`);return;}
    const data=await request('/api/changes?'+new URLSearchParams({project:projectId,after}));
    openDialog('用户修改记录',`<p>共 ${data.latest} 次保存 · 当前显示 ${after+1}–${data.cursor}。查看记录不会标记 AI 已读。</p>${data.changes.map(x=>`<details class="change-entry"><summary><b>${h(x.title)}</b><small>${h(x.time)} · #${x.sequence}</small></summary><p>${h(x.prompt)}</p><h4>保存内容</h4><pre>${h(JSON.stringify(x.request,null,2))}</pre><details><summary>保存前后与资产版本</summary><pre>${h(JSON.stringify({before:x.before,after:x.after},null,2))}</pre></details></details>`).join('')||'<p>暂无网页保存记录。</p>'}<div class="dialog-actions">${after?V.button('从第一条查看','projectHistory',projectId):''}${data.more?V.button('下一页','historyNext',`${projectId}:${data.cursor}`):''}</div>`,'picker-dialog');
  }
  async function copyPrompt(p=active(),tab=ui.tab){await showPrompt('回到 GPT，响应最新修改',C.prompt(p,tab));}
  eventDialog.addEventListener('cancel',event=>{event.preventDefault();foldInbox();});
  eventDialog.addEventListener('input',event=>{
    const form=event.target.closest('[data-event-answer]');if(!form)return;
    const data=new FormData(form);eventUi.drafts[form.dataset.eventAnswer]={choices:data.getAll('choices'),text:String(data.get('text')||''),project:data.get('project')};rememberEvents();
  });
  eventDialog.addEventListener('click',async event=>{
    const el=event.target.closest('button');if(!el)return;
    const q=allEvents().find(q=>q.id===eventUi.selected),p=q&&state.projects.find(p=>p.id===q.project);
    if(el.hasAttribute('data-event-fold')){foldInbox();return;}
    if(el.dataset.eventTab){eventUi.tab=el.dataset.eventTab;renderInbox();return;}
    if(el.dataset.eventId){eventUi.selected=el.dataset.eventId;renderInbox();return;}
    if(el.hasAttribute('data-event-prompt')){await copyPrompt(p,C.stages[q.stage]?.tabs[0][0]||'brief');return;}
    if(el.hasAttribute('data-event-create')){foldInbox();await action('newProject','');return;}
    if(el.hasAttribute('data-event-form')||el.hasAttribute('data-event-asset')){
      const id=el.dataset.eventAsset||q.document;
      const d=p&&C.doc(p,id),stage=q.form==='allocation'?3:d?.stage||0,tab=q.form==='allocation'?'allocation':d?C.stages[stage].tabs[0][0]:'brief';
      foldInbox();ui.projectId=p.id;location.hash=`${p.id}/${stage}/${tab}${d?'/'+d.id:''}`;parseRoute();
    }
  });
  eventDialog.addEventListener('submit',async event=>{
    const form=event.target.closest('[data-event-answer]');if(!form)return;event.preventDefault();
    const q=allEvents().find(q=>q.id===form.dataset.eventAnswer),data=new FormData(form),disposition=event.submitter?.value||'submit';
    try{
      const p=state.projects.find(p=>p.id===q.project);
      if(disposition==='submit'&&q.kind==='form'&&p&&(ui.briefDrafts[p.id]!==undefined||ui.allocationDrafts[p.id]!==undefined||Object.keys(ui.drafts).some(k=>k.startsWith(p.id+':'))))throw Error('本项目有未保存的编辑，请先保存后再提交事件。');
      const answer={choices:data.getAll('choices'),text:String(data.get('text')||''),disposition,event_revision:q.eventRevision};
      if(q.kind==='form'){answer.form_revision=form.dataset.formRevision;if(q.form==='project')answer.project=data.get('project');}
      await commit({type:'answer',value:{id:q.id,answer}},q.project);
      delete eventUi.drafts[q.id];eventUi.tab='history';eventUi.selected=q.id;rememberEvents();syncInbox(false);
      notify('响应已保存，等待 Codex 会话接收。');
    }catch(error){notify(error.message,true);}
  });
  dialog.addEventListener('close',()=>setTimeout(()=>syncInbox(),0));
  function locationField(){
    return `<label for="project-parent">保存到父目录</label><div class="location-input"><input id="project-parent" name="parent" value="${h(locationProject?'':state.defaultProjectParent)}" placeholder="填写完整路径"><button type="button" class="button" data-action="browseLocation">浏览目录</button></div><p class="small-note" id="location-target"></p><section id="location-browser" hidden></section>`;
  }
  function locationPreview(){
    const input=dialog.querySelector('#project-parent');if(!input)return;
    const parent=input.value.trim(),name=locationProject?.root.split(/[\\/]/).pop()||dialog.querySelector('form').dataset.id;
    dialog.querySelector('#location-target').textContent=parent?`目标目录：${parent.replace(/[\\/]+$/,'')}/${name}`:`默认目标目录：${state.defaultProjectParent}/${name}`;
  }
  async function browseLocation(path){
    const data=(await mutate('folders',{path:path||dialog.querySelector('#project-parent').value||ui.workspaceRoot})).result;
    const panel=dialog.querySelector('#location-browser');panel.hidden=false;
    panel.innerHTML=`<p class="location-path">${h(data.path)}</p><div class="location-shortcuts"><button type="button" class="button" data-location-dir="${h(data.parent)}">上一级</button><button type="button" class="button" data-location-dir="${h(ui.workspaceRoot)}">工作目录</button><button type="button" class="button primary" data-location-select="${h(data.path)}">选择此目录</button></div><div class="location-directories">${data.entries.map(e=>`<button type="button" class="directory-row" data-location-dir="${h(e.path)}">▱ ${h(e.name)}</button>`).join('')||'<p class="quiet-empty">没有子目录，可选择当前目录。</p>'}</div>`;
  }
  async function showPicker(mode,dir=''){
    if(!picker||picker.mode!==mode)picker={mode,selected:new Map(),dir:''};
    const data=(await mutate('files',{path:dir})).result;picker.dir=data.dir;
    const pdfOnly=mode==='papers'||mode.startsWith('attach:');
    const parts=[]; // 绝对路径由服务返回，上一级导航兼容盘符与 WSL。
    openDialog(pdfOnly?'选择工作目录中的 PDF':'选择课题参考资料',`<div class="picker-location"><span class="connection-dot"></span><b>本机文件选择</b><p>${h(data.root)}</p></div><div class="picker-breadcrumb"><button data-directory="">文件系统根目录</button><button data-directory="${h(data.parent)}">上一级</button><span>${h(data.dir)}</span>${parts.map((part,i)=>`<span>/</span><button data-directory="${h(parts.slice(0,i+1).join('/'))}">${h(part)}</button>`).join('')}</div><div class="file-picker-list">${data.entries.filter(f=>f.directory||!pdfOnly||f.name.toLowerCase().endsWith('.pdf')).map(f=>f.directory?`<button class="directory-row" data-directory="${h(f.path)}"><span>▱</span><b>${h(f.name)}</b><small>打开目录 →</small></button>`:`<label class="file-row"><input type="checkbox" data-pick-path="${h(f.path)}" data-name="${h(f.name)}" data-size="${f.size}" ${picker.selected.has(f.path)?'checked':''}><span class="file-icon">${h(f.name.split('.').pop().toUpperCase())}</span><b>${h(f.name)}</b><small>${Math.max(1,Math.round(f.size/1024))} KB</small></label>`).join('')||'<p class="quiet-empty">这个目录中没有可选资料。</p>'}</div><footer class="picker-footer"><span id="picked-count">已选择 ${picker.selected.size} 个文件</span><div><button class="button" data-close>取消</button><button class="button primary" data-action="confirmPicker">${mode.startsWith('attach:')?'关联此 PDF':'添加到项目'}</button></div></footer><p class="small-note">选中资料复制到项目目录。此后阅读、编辑和迁移使用项目内副本，来源文件保持不变。</p>`,'picker-dialog');
  }
  async function confirmPicker(){
    if(!picker?.selected.size)throw Error('请先选择文件。');
    const files=[...picker.selected.values()];
    if(picker.mode.startsWith('attach:')){
      if(files.length!==1)throw Error('每篇论文只关联一个 PDF，请选择一个文件。');
      await commit({type:'attachPdf',value:{paperId:picker.mode.slice(7),path:files[0].path}});
    }else if(picker.mode==='papers'){
      await commit({type:'addPapers',value:files.map(f=>({...f,id:crypto.randomUUID()}))});
    }else{
      await commit({type:'references',value:files});
    }
    picker=null;dialog.close();render();notify('资料已添加到当前项目。');
  }
  function download(document){
    const text=ui.drafts[`${ui.projectId}:${document.id}`]??document.body;
    const url=URL.createObjectURL(new Blob([text],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=document.title.replace(/[<>:"/\\|?*]/g,'-')+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function action(type,value){
    const p=active();
    if(type==='history'){await showHistory();return;}
    if(type==='projectHistory'){await showHistory(value);return;}
    if(type==='historyNext'){const [id,cursor]=value.split(':');await showHistory(id,Number(cursor));return;}
    if(type==='editUnitPlan'){ui.unitPlanEdit={project:p.id,revision:p.unitPlanRevision,units:structuredClone(p.writingUnits)};openDialog('调整单元字数预算',`<form data-form="unit-budget"><p>各章节合计须与字数规划一致。预算变化的单元需要按新计划确认稿件。</p>${p.writingUnits.map((u,i)=>`<label>${h(u.title)}<input name="unit-${i}" type="number" min="0" max="100000" required value="${u.targetWords}"></label>`).join('')}<button class="button primary">保存单元预算</button></form>`);return;}
    if(type==='guidance'){const guide=await request(`/api/guidance?project=${encodeURIComponent(p.id)}&stage=${ui.stage}`);openDialog(C.stages[ui.stage].name+' · 研究经验',`<p class="small-note">网页与 AI 共用的长期研究经验（所有课题共享）：${h(guide.path)}</p><article class="markdown-body">${V.markdown(guide.body).html}</article>`,'picker-dialog');return;}
    if(type==='newProject'){locationProject=null;openDialog('新建一个研究项目',`<form data-form="create" data-id="${crypto.randomUUID()}"><label for="project-name">项目名称</label><input id="project-name" name="name" placeholder="给你的研究起一个名字" minlength="2" maxlength="100" required><label for="project-type">申请类型</label><select id="project-type" name="type"><option>青年项目</option><option>面上项目</option><option>校内基金</option><option>自选项目</option></select>${B.fields()}${locationField()}<p class="small-note">从空白课题准备开始。研究目标和参考资料进入项目后再填写。</p><button class="button primary" type="submit">创建项目 →</button></form>`);locationPreview();return;}
    if(type==='openFolder'){await mutate('openFolder',{},value);notify('已请求本地文件管理器打开项目目录。');return;}
    if(type==='browseLocation'){await browseLocation();return;}
    if(type==='relocate'){
      locationProject={...state.projects.find(x=>x.id===value)};
      openDialog('迁移项目位置',`<form data-form="relocate"><p><b>${h(locationProject.name)}</b></p><p class="location-path">当前位置：${h(locationProject.root)}</p>${locationField()}<p class="small-note">普通项目校验复制后切换位置，旧目录保留为备份；Git worktree 由 Git 移动。迁移期间请勿通过外部工具修改项目文件。</p><button class="button primary" type="submit">确认迁移</button></form>`);
      dialog.querySelector('#project-parent').required=true;locationPreview();return;
    }
    if(type==='open'){openProject(value);return;}
    if(type==='home'){location.hash='';return;}
    if(type==='chat'){showChat();return;}
    if(type==='guide'){guide();return;}
    if(type==='copyPrompt'){await copyPrompt();return;}
    if(type==='picker'){await showPicker(value);return;}
    if(type==='confirmPicker'){await confirmPicker();return;}
    if(type==='archive'){await commit({type:'archive'},value);render();notify('项目归档状态已更新，资料仍然保留。');return;}
    if(type==='deleteAsk'){
      const target=state.projects.find(p=>p.id===value);deleteId=value;
      openDialog('删除这个项目？',`<p>将删除本工作台中的 <b>${h(target.name)}</b>，从书架移除项目记录。磁盘上的 ${target.docs.length} 份资料将保留，可从项目目录找回。</p><p>当前 GPT 工作目录中的原始资料不会被删除。</p><div class="dialog-actions"><button class="button" data-close>保留项目</button><button class="button danger" data-action="delete">从书架移除</button></div>`);return;
    }
    if(type==='delete'){
      await commit({type:'delete'},deleteId);
      for(const key of Object.keys(ui.drafts))if(key.startsWith(deleteId+':'))delete ui.drafts[key];
      delete ui.briefDrafts[deleteId];delete ui.allocationDrafts[deleteId];rememberDrafts();dialog.close();deleteId='';render();notify('项目已移除，项目文件仍保留在磁盘。');return;
    }
    if(type==='edit'){const key=p.id+':'+value;if(ui.draftBases[key]===undefined)ui.draftBases[key]=C.doc(p,value).revision;ui.editId=ui.editId===value?'':value;render();return;}
    if(type==='discard'){delete ui.drafts[`${p.id}:${value}`];delete ui.draftBases[`${p.id}:${value}`];ui.editId='';rememberDrafts();render();return;}
    if(type==='saveDoc'){
      const key=`${p.id}:${value}`,submitted=ui.drafts[key]??C.doc(p,value).body;
      const saved=await commit({type:'saveDoc',value:{id:value,body:submitted}},p.id);
      C.acknowledgeDraft(ui.drafts,key,submitted);if(ui.drafts[key]===undefined){delete ui.draftBases[key];ui.editId='';}else ui.draftBases[key]=saved.revision;rememberDrafts();render();notify(ui.drafts[key]!==undefined?'已保存提交版本，后续输入仍保留为未保存草稿。':'Markdown 已保存到当前项目。');return;
    }
    if(type==='download'){download(C.doc(p,value));return;}
    if(type==='reference'){
      const ref=p.references.find(r=>r.path===value),url=C.doc(p,ref.id)?.url||'/api/file?path='+encodeURIComponent(value);
      if(C.doc(p,ref.id)?.body){ui.docId=ref.id;ui.tab='preparation';ui.editId='';render();return;}
      openDialog(ref.name,ref.kind==='pdf'?V.pdfFrame(url):`<p>此资料已关联到当前课题。</p><a class="button" href="${h(url)}">下载原始资料</a>`,'picker-dialog');return;
    }
    if(['generate','complete','readingTemplate','startDoc'].includes(type)){guide();return;}
    if(type==='pause'){await commit({type:'pause',value:{}});render();guide('已暂停 AI 驱动，待办和已提交意见仍保留。回到 GPT 可继续。');return;}
    if(type==='latest'){const d=C.doc(p,value);openDialog('磁盘上的最新版本',`<pre class="latest-version">${h(d.body)}</pre><p>当前编辑草稿保留。将需要的修改合并后，点击“采用此版本为基准”。</p>${V.button('采用此版本为基准','rebase',value,'primary')}`);return;}
    if(type==='latestTopic'){openDialog('最新课题说明',`<pre class="latest-version">${h(p.topic)}</pre><p>输入框里的草稿保留，请合并后更新基准。</p>${V.button('采用此版本为基准','rebaseTopic','','primary')}`);return;}
    if(type==='rebaseTopic'){ui.briefBases[p.id]=p.topicRevision;rememberDrafts();dialog.close();render();return;}
    if(type==='rebase'){ui.draftBases[p.id+':'+value]=C.doc(p,value).revision;rememberDrafts();dialog.close();render();return;}
    if(['removeReference','removePaper','checkReview'].includes(type)){await commit({type,value});render();return;}
  }
  document.addEventListener('click',async event=>{
    const target=event.target.closest('button,a');if(!target)return;
    try{
      if(target.matches('[data-budget-add],[data-budget-default],[data-budget-remove],[data-budget-move]')){const form=target.closest('form');B.operate(target,form);if(form.dataset.form==='allocation'){ui.allocationDrafts[ui.projectId]=B.read(form);rememberDrafts();}return;}
      if(target.hasAttribute('data-location-dir')){await browseLocation(target.dataset.locationDir);return;}
      if(target.hasAttribute('data-location-select')){dialog.querySelector('#project-parent').value=target.dataset.locationSelect;dialog.querySelector('#location-browser').hidden=true;locationPreview();return;}
      if(target.hasAttribute('data-close')){dialog.close();return;}
      if(target.hasAttribute('data-directory')){await showPicker(picker.mode,target.dataset.directory);return;}
      if(target.dataset.shelf){ui.archived=target.dataset.shelf==='archived';render();return;}
      if(target.dataset.stage!==undefined){route(Number(target.dataset.stage));return;}
      if(target.dataset.tab){route(ui.stage,target.dataset.tab);if(location.hash.endsWith('/'+target.dataset.tab)){ui.tab=target.dataset.tab;render();}return;}
      if(target.dataset.asset){ui.docId=target.dataset.asset;ui.editId='';render();return;}
      if(target.dataset.paper){ui.paperId=target.dataset.paper;ui.editId='';render();return;}
      if(target.dataset.paperMode){ui.paperMode=target.dataset.paperMode;ui.editId='';render();return;}
      if(target.dataset.heading){
        if(ui.editId){ui.editId='';render();}
        document.getElementById(target.dataset.heading)?.scrollIntoView({behavior:'smooth',block:'start'});return;
      }
      if(target.dataset.action)await action(target.dataset.action,target.dataset.value||'');
    }catch(error){notify(error.message,true);}
  });
  document.addEventListener('input',event=>{
    const el=event.target,p=active();
    if(el.id==='project-parent')locationPreview();
    if(el.dataset.editor){const key=p.id+':'+el.dataset.editor;if(ui.draftBases[key]===undefined)ui.draftBases[key]=C.doc(p,el.dataset.editor).revision;ui.drafts[`${p.id}:${el.dataset.editor}`]=el.value;rememberDrafts();growEditor();}
    if(el.hasAttribute('data-brief')){if(ui.briefBases[p.id]===undefined)ui.briefBases[p.id]=p.topicRevision??null;ui.briefDrafts[p.id]=el.value;rememberDrafts();}
    if(el.hasAttribute('data-paper-search')){const q=el.value.trim().toLowerCase();document.querySelectorAll('.paper-item').forEach(item=>item.hidden=!item.textContent.toLowerCase().includes(q));}
    if(el.closest('[data-budget]')){const form=el.closest('form'),value=B.refresh(form);if(form.dataset.form==='allocation'){ui.allocationDrafts[p.id]=value;rememberDrafts();}}

  });
  document.addEventListener('change',async event=>{
    const el=event.target;
    // 原生下拉选择共享方法；请求失败时恢复服务端确认的选择。
    if(el.dataset.pickPath){if(el.checked)picker.selected.set(el.dataset.pickPath,{path:el.dataset.pickPath,name:el.dataset.name,size:Number(el.dataset.size)});else picker.selected.delete(el.dataset.pickPath);document.getElementById('picked-count').textContent=`已选择 ${picker.selected.size} 个文件`;}
    if(el.dataset.review!==undefined){try{await action('checkReview',el.dataset.review);}catch(error){el.checked=!el.checked;notify(error.message,true);}}
  });
  document.addEventListener('submit',async event=>{
    const form=event.target.closest('[data-form]');if(!form)return;event.preventDefault();const data=new FormData(form);
    try{
      if(form.dataset.form==='unit-budget'){const edit=ui.unitPlanEdit;if(!edit||edit.project!==ui.projectId)throw new Error('课题已切换，请重新打开单元计划。');const units=edit.units.map((u,i)=>({...u,targetWords:Number(data.get('unit-'+i))}));await commit({type:'plan-units',value:{base_revision:edit.revision,units}},edit.project);dialog.close();state=await request('/api/state');render();notify('单元预算已保存，受影响的稿件需要重新确认。');return;}
      if(form.dataset.form==='create'){const id=form.dataset.id;await commit({type:'create',value:{...B.read(form),id,name:data.get('name'),type:data.get('type'),parent:String(data.get('parent')||'').trim()}});dialog.close();openProject(id);notify('项目已创建，从课题准备开始。');}
      if(form.dataset.form==='relocate'){
        const target=locationProject;
        notify('正在迁移并校验文件，请勿关闭服务或修改项目目录。');
        const result=await commit({type:'relocate',value:{parent:String(data.get('parent')).trim(),base_root:target.root}},target.id);
        render();openDialog('项目位置已更新',`<p class="location-path">当前位置：${h(result.root)}</p>${result.retainedRoot?`<p class="small-note location-path">旧目录已保留为备份，不再同步：${h(result.retainedRoot)}</p>`:''}${V.button('打开项目文件夹','openFolder',target.id)}`);locationProject=null;notify('迁移完成，项目已使用新位置。');
      }
      if(form.dataset.form==='brief'){const projectId=ui.projectId,submitted=String(data.get('topic'));const saved=await commit({type:'brief',value:submitted},projectId);C.acknowledgeDraft(ui.briefDrafts,projectId,submitted);if(ui.briefDrafts[projectId]===undefined)delete ui.briefBases[projectId];else ui.briefBases[projectId]=saved.revision;rememberDrafts();render();notify(ui.briefDrafts[projectId]!==undefined?'已保存提交版本，后续输入仍保留。':'课题说明已保存。');}
      if(form.dataset.form==='allocation'){
        const p=active(),submitted=B.read(form);
        await commit({type:'allocate',value:submitted},p.id);
        if(JSON.stringify(ui.allocationDrafts[p.id])===JSON.stringify(submitted))delete ui.allocationDrafts[p.id];
        rememberDrafts();render();notify(ui.allocationDrafts[p.id]?'字数规划已保存提交版本，后续输入仍保留。':'字数规划已保存。');

      }
    }catch(error){notify(error.message,true);}
  });
  window.addEventListener('hashchange',()=>{if(dialog.open)dialog.close();ui.editId='';ui.docId='';parseRoute();window.scrollTo(0,0);});
  window.addEventListener('beforeunload',event=>{if(Object.keys(ui.drafts).length||Object.keys(ui.briefDrafts).length||Object.keys(ui.allocationDrafts).length){event.preventDefault();event.returnValue='';}});
  // SSE 只通知版本。断线重连也重读快照；草稿与表单留在原处。
  function connectEvents(){
    const events=new EventSource('/api/events');
    events.onmessage=async()=>{
      if(busy){setTimeout(()=>events.onmessage(),500);return;}
      try{
        const latest=await request('/api/state');if(latest.revision<=state.revision)return;
        const viewData=p=>JSON.stringify(p&&{...p,questions:undefined,status:undefined,step:undefined});
        const previous=viewData(active()),scroll=window.scrollY,toc=document.querySelector('.toc-scroll')?.scrollTop||0;
        // 自动弹窗会改变焦点，因此先记录主页面是否在编辑；事件变化不重建资料表单。
        const editing=ui.editId||document.activeElement?.matches('input,textarea,select');
        state=latest;syncInbox();
        const label=document.querySelector('[data-execution]');if(label&&active())label.textContent=C.executionLabel(active());
        if(active()&&previous===viewData(active()))return;
        if(editing){
          if(!document.getElementById('live-conflict')){
            const banner=document.createElement('div');banner.id='live-conflict';banner.className='draft-banner';
            banner.innerHTML=ui.editId?`文件已更新，输入已保留。${V.button('查看最新版本与合并','latest',ui.editId)}`:`课题或项目资料已更新。${V.button('查看最新课题','latestTopic')}`;
            document.querySelector('.document-column,.preparation-grid')?.prepend(banner);
          }
          notify('项目资料已更新，当前输入已保留；保存时将检查版本。');return;
        }
        if(previous!==viewData(active())||!active()){render();window.scrollTo(0,scroll);const nav=document.querySelector('.toc-scroll');if(nav)nav.scrollTop=toc;}
      }catch(error){notify('连接暂时中断，恢复后会同步资料。',true);}
    };
    events.onerror=()=>notify('实时连接中断，正在重连。',true);
  }
  showCodexNotice();
  try{const [loaded,workspace]=await Promise.all([request('/api/state'),request('/api/workspace')]);state=loaded;ui.workspaceRoot=workspace.root;parseRoute();connectEvents();syncInbox();}
  catch(error){app.innerHTML=`<main class="startup-error"><h1>连接本地研究工作台</h1><p>${h(error.message)}</p><p>请通过workbench/server.py 启动后访问页面。此版本需要本地服务来选择工作目录资料和保存编辑。</p><a class="button" href="/">重新连接</a></main>`;}
})();
