/* 每轮只读未读索引；没有修改时不产生上下文，不扫描资产或启动 WSL。 */
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const home=os.homedir();
function read(file){try{return JSON.parse(fs.readFileSync(file,'utf8'));}catch{return null;}}
const config=read(path.join(home,'.grant-master','hook.json'));
const feed=process.env.GRANT_MASTER_FEED||config?.feed||path.join(home,'.grant-master','workbench','change-feed.json');
const pending=read(feed);
if(Array.isArray(pending)&&pending.length){
  let input='';process.stdin.setEncoding('utf8');process.stdin.on('data',chunk=>input+=chunk);
  process.stdin.on('end',()=>{
    let event;try{event=JSON.parse(input).hook_event_name;}catch{}
    if(!['UserPromptSubmit','SessionStart'].includes(event))event='UserPromptSubmit';
    const rows=pending.slice(0,15).map(p=>`${p.id}（${p.name}）：${p.revision-p.read} 项，${p.latest?.title||'用户保存'}；目录 ${p.root}`);
    const context='Grant Master 有用户最新修改。继续涉及这些项目的工作前，运行插件 workbench/gm.py changes --project ID，逐页读取直到 more=false，并响应修改；随后读 context。不得绕过接口覆盖文件。未读记录：\n'+rows.join('\n')+(pending.length>15?'\n另有项目未读，运行 gm context 查看。':'');
    process.stdout.write(JSON.stringify({hookSpecificOutput:{hookEventName:event,additionalContext:context}}));
  });
}
