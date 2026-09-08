/* 项目状态：查看阶段与完成进度分开，资产和编辑只属于当前项目。 */
(function(root){
  'use strict';
  const stages=[
    {id:'preparation',name:'课题准备',description:'从你的问题和已有资料开始。',tabs:[['brief','课题与资料'],['preparation','首轮分析']]},
    {id:'literature',name:'文献调研',description:'把论文、阅读笔记和新的研究判断放在一起。',tabs:[['papers','文献库'],['research-plan','调研计划'],['perspective','最新视角']]},
    {id:'scheme',name:'方案制定',description:'用一份完整方案，收敛研究主线。',tabs:[['scheme','完整方案'],['decisions','决策记录']]},
    {id:'outline',name:'大纲规划',description:'明确篇幅和论证结构，再开始写作。',tabs:[['outline','完整大纲'],['allocation','字数规划']]},
    {id:'writing',name:'正文写作',description:'始终在完整稿件中阅读、修改和审查。',tabs:[['manuscript','完整正文'],['review','审阅与修订'],['assembly','组装检查']]}
  ];
  const doc=(p,id)=>p.docs.find(d=>d.id===id);
  // 保存返回时只确认已经提交的内容，用户在等待期间输入的后续草稿必须保留。
  function acknowledgeDraft(drafts,key,submitted){if(drafts[key]===submitted)delete drafts[key];}
  // 每个阶段边界都有明确研究意图，提示只供复制，不启动模型或改变进度。
  const intentions={brief:'读取课题说明和参考资料，完成首轮分析',preparation:'核对首轮分析并推进文献调研',papers:'整理文献、核验全文并生成阅读报告', 'research-plan':'执行调研计划并据证据调整检索',perspective:'核对最新文献视角并收敛整体方案',scheme:'核对完整方案并推进大纲规划',decisions:'处理方案决策并更新相关报告',outline:'核对大纲后推进正文写作',allocation:'读取已保存的字数分配并更新完整大纲',manuscript:'读取完整正文，完成写作、组装、审阅及修订',review:'处理审阅意见并修订当前全文',assembly:'检查全文组装与审阅状态，完成最终文档输出',output:'核对最终交付文件，说明成果及尚存限制'};
  function prompt(p,tab='brief'){
    const start=p?`请继续 Grant Master 项目「${p.name}」（项目 ID：${p.id}）。先读取工作台 context，使用其中的最新项目目录、资料版本和进度，优先处理已提交但尚未确认的用户回答。当前希望你${intentions[tab]||'处理我保存的资料或修改'}。`:'请使用 grant-master:workbench 启动研究旅程，先读取工作台 context；若尚未选择项目，请投递选择或新建项目的事件并阻塞等待。';
    return start+'请基于实际进度持续推进完整研究流程至最终交付；需要我补充、选择或确认时，投递到网页右上角 AI 待办并阻塞等待，收到回答或拒绝后处理并确认。若执行曾中断，恢复原事件与未处理响应，不重复提问，不跳过前置工作。';
  }
  const executionLabel=p=>({idle:'等待 GPT 推进',running:'AI 最后报告：'+(p.step||'研究中'),waiting:'有待处理事项',paused:'已暂停，待办仍可处理',cancelled:'已取消',complete:'已交付'}[p.status]||p.status);
  const api={stages,doc,acknowledgeDraft,intentions,prompt,executionLabel};root.Journey=api;if(typeof module!=='undefined')module.exports=api;
})(globalThis);
