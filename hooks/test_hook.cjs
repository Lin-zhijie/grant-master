/* 快速 hook 的可运行验收：空索引静默、未读注入、没有扫描或消费操作。 */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),{spawnSync}=require('node:child_process');
const base=path.resolve(process.argv[2]||os.tmpdir());
const folder=fs.mkdtempSync(path.join(base,'gm-hook-check-')),feed=path.join(folder,'feed.json');
const hook=path.join(__dirname,'user-changes.cjs'),times=[];
try{
  fs.writeFileSync(feed,'[]');
  for(let n=0;n<20;n++){
    const start=performance.now(),r=spawnSync(process.execPath,[hook],{env:{...process.env,GRANT_MASTER_FEED:feed},input:JSON.stringify({hook_event_name:'UserPromptSubmit'}),encoding:'utf8',windowsHide:true});
    times.push(performance.now()-start);assert.equal(r.status,0,r.stderr);assert.equal(r.stdout,'');
  }
  fs.writeFileSync(feed,JSON.stringify([{id:'topic',name:'试验课题',root:'/tmp/project',revision:3,read:1,latest:{title:'保存大纲'}}]));
  const r=spawnSync(process.execPath,[hook],{env:{...process.env,GRANT_MASTER_FEED:feed},input:JSON.stringify({hook_event_name:'SessionStart'}),encoding:'utf8',windowsHide:true});
  const context=JSON.parse(r.stdout).hookSpecificOutput;assert.equal(context.hookEventName,'SessionStart');assert.match(context.additionalContext,/gm.py changes/);assert.match(context.additionalContext,/2 项/);assert.equal(JSON.parse(fs.readFileSync(feed))[0].read,1);
  times.sort((a,b)=>a-b);console.log(JSON.stringify({runs:times.length,medianMs:Math.round(times[10]),p95Ms:Math.round(times[18]),maxMs:Math.round(times[19]),result:'PASS'},null,2));
}finally{assert.ok(path.resolve(folder).startsWith(base+path.sep));fs.rmSync(folder,{recursive:true,force:true});}
