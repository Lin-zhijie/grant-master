/* 项目状态：查看阶段与完成进度分开，资产和编辑只属于当前项目。 */
(function(root){
  'use strict';
  const stages=[
    {id:'preparation',name:'课题准备',description:'从你的问题和已有资料开始。',tabs:[['brief','课题与资料'],['preparation','首轮分析']]},
    {id:'literature',name:'文献调研',description:'把论文、阅读笔记和新的研究判断放在一起。',tabs:[['papers','文献库'],['research-plan','调研计划'],['perspective','最新视角']]},
    {id:'scheme',name:'方案制定',description:'用一份完整方案，收敛研究主线。',tabs:[['scheme','完整方案'],['decisions','决策记录']]},
    {id:'outline',name:'大纲规划',description:'明确篇幅和论证结构，再开始写作。',tabs:[['allocation','字数规划'],['outline','完整大纲'],['units','单元规划']]},
    {id:'writing',name:'正文写作',description:'始终在完整稿件中阅读、修改和审查。',tabs:[['manuscript','完整正文'],['review','审阅与修订'],['assembly','组装检查'],['units','单元进度']]}
  ];
  const doc=(p,id)=>p.docs.find(d=>d.id===id);
  // 保存返回时只确认已经提交的内容，用户在等待期间输入的后续草稿必须保留。
  function acknowledgeDraft(drafts,key,submitted){if(drafts[key]===submitted)delete drafts[key];}
  // 每个阶段边界都有明确研究意图，提示只供复制，不启动模型或改变进度。
  const intentions={units:'按单元计划规划、续写、返修并组装全文',brief:'澄清研究目标与已有条件',preparation:'完成或修订首轮分析',papers:'整理文献、核验全文并生成阅读报告', 'research-plan':'制定文献调研问题与检索计划',perspective:'综合文献证据与最新视角',scheme:'制定或修订完整方案',decisions:'处理方案决策并更新相关报告',outline:'规划完整大纲与篇幅',allocation:'读取已保存的字数分配并更新完整大纲',manuscript:'读取完整正文，完成写作、组装、审阅及修订',review:'处理审阅意见并修订当前全文',assembly:'检查全文组装与审阅状态，完成最终文档输出',output:'核对最终交付文件，说明成果及尚存限制'};
  function prompt(p,tab='brief'){
    return p?`请使用 Grant Master，读取项目 ${p.id}（${p.name}）的用户最新修改记录，逐页读完并响应；以用户最新保存的修改为调整依据，同步字数规划、完整大纲和单元规划，再处理受影响的报告与稿件。需要明确事项时通过网页待办收集。`:'请使用 Grant Master 查看用户最新修改，协助我选择课题，读取该项目修改记录并响应。';
  }
  const executionLabel=p=>({idle:'等待 GPT 推进',running:'AI 最后报告：'+(p.step||'研究中'),waiting:'有待处理事项',paused:'已暂停，待办仍可处理',cancelled:'已取消',complete:'已交付'}[p.status]||p.status);
  const api={stages,doc,acknowledgeDraft,intentions,prompt,executionLabel};root.Journey=api;if(typeof module!=='undefined')module.exports=api;
})(globalThis);
