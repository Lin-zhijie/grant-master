/* 字数与目录编辑器：用户最新修改用于协调各视图，比例计算只负责即时预览。 */
(function(root){
  const h=window.JourneyViews.h;
  const defaults=()=>[{title:'立项依据',ratio:30},{title:'研究内容',ratio:45},{title:'研究基础',ratio:15},{title:'其他说明',ratio:10}];
  function read(form){return {target:Number(form.querySelector('[name=target]').value),allocations:Array.from(form.querySelectorAll('[data-budget-row]')).map(row=>({title:row.querySelector('[data-section-title]').value,ratio:Number(row.querySelector('[data-section-ratio]').value)}))};}
  function fields(target=10000,rows=defaults(),readonly=false){
    return `<fieldset class="budget-settings" data-budget ${readonly?'disabled':''}><legend>大纲目录与字数</legend><label>申请书总字数<input name="target" type="number" min="500" max="100000" step="1" required value="${h(target)}"></label><p class="small-note">调研、方案和写作均按此体量规划。修改后由 AI 同步完整大纲和单元规划。</p><div class="budget-rows">${rows.map((a,i)=>`<div data-budget-row><input data-section-title aria-label="第 ${i+1} 部分名称" required maxlength="100" value="${h(a.title)}"><label><input data-section-ratio aria-label="第 ${i+1} 部分比例" type="number" min="0" max="100" step="any" required value="${h(a.ratio??a.words*100/target)}">%</label><output data-section-words>${Math.floor(target*(a.ratio??a.words*100/target)/100)} 字</output><button type="button" data-budget-move="-1" aria-label="上移第 ${i+1} 部分" ${i===0?'disabled':''}>↑</button><button type="button" data-budget-move="1" aria-label="下移第 ${i+1} 部分" ${i===rows.length-1?'disabled':''}>↓</button><button type="button" data-budget-remove aria-label="删除第 ${i+1} 部分">×</button></div>`).join('')}</div><p data-unallocated role="status">未分配 ${target-rows.reduce((n,a)=>n+(a.words??Math.floor(target*a.ratio/100)),0)} 字</p><div class="budget-tools"><button type="button" class="button" data-budget-add>＋ 添加部分</button><button type="button" class="button" data-budget-default>使用默认模板</button></div></fieldset>`;
  }
  function refresh(form){
    const value=read(form),ratios=value.allocations.map(a=>a.ratio),sum=ratios.reduce((a,b)=>a+b,0),words=ratios.map(r=>Math.floor(value.target*r/100));
    if(Math.abs(sum-100)<1e-9)words[ratios.indexOf(Math.max(...ratios))]+=value.target-words.reduce((a,b)=>a+b,0);
    const remaining=value.target-words.reduce((a,b)=>a+b,0),over=sum>100+1e-9||remaining<0;
    form.querySelectorAll('[data-section-words]').forEach((el,i)=>el.textContent=words[i]+' 字');
    const label=form.querySelector('[data-unallocated]');label.textContent=over?`超出总量：比例合计 ${sum.toFixed(2)}%，请调整后保存。`:`未分配 ${remaining} 字 · 比例合计 ${sum.toFixed(2)}%`;
    label.classList.toggle('attention',over);
    form.querySelector('[name=target]').setCustomValidity(over?'分配不能超过总量。':'');
    return value;
  }
  function operate(button,form){
    const value=read(form),rows=value.allocations,index=Array.from(form.querySelectorAll('[data-budget-row]')).indexOf(button.closest('[data-budget-row]'));
    if(button.hasAttribute('data-budget-add'))rows.push({title:'新的部分',ratio:0});
    else if(button.hasAttribute('data-budget-default'))value.allocations=defaults();
    else if(button.hasAttribute('data-budget-remove')){if(rows.length===1)return;rows.splice(index,1);}
    else if(button.dataset.budgetMove){const next=index+Number(button.dataset.budgetMove);if(next<0||next>=rows.length)return;[rows[index],rows[next]]=[rows[next],rows[index]];}
    form.querySelector('[data-budget]').outerHTML=fields(value.target,value.allocations);refresh(form);
    return value;
  }
  root.BudgetEditor={fields,read,refresh,operate};
})(window);
