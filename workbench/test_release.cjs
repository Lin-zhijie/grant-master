/* 发布边界检查：直接执行安装器的路径过滤规则，禁止复制凭据和运行资料。 */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..');
const installer=fs.readFileSync(path.join(root,'scripts/codex/install-codex.mjs'),'utf8');
const body=installer.match(/filter\(source\)\s*\{([\s\S]*?)\n\s*\},/)[1];
const filter=new Function('source','repoRoot','path',body);
for(const file of ['AGENTS.md','runs/notes.md','.grant-master/projects/demo/literature/methods/ars/SKILL.md','.grant-master/projects/demo/.grant-master-project.json','.grant-master/connection.json','.grant-master/state.json','.grant-master/server.lock','.grant-master/cache/paper.pdf','.grant-master/projects/private/preparation/topic.md','.grant-master/projects/demo/history/old.md','nested/.grant-master/state.json','workbench/__pycache__/store.pyc','node_modules/pkg/index.js']){
  assert.equal(filter(path.join(root,file),root,path),false,file);
}
for(const file of ['.grant-master/README.md','.grant-master/demo.json','.grant-master/projects/demo/preparation/topic.md','.grant-master/projects/demo/writing/manuscript.md','SECURITY.md','workbench/server.py','workbench/site/index.html','workbench/site/vendor/pdfjs/pdf.mjs','workbench/site/vendor/pdfjs/wasm/openjpeg.wasm','skills/auto/SKILL.md']){
  assert.equal(filter(path.join(root,file),root,path),true,file);
  assert.ok(fs.existsSync(path.join(root,file)),file);
}
// 每一份索引资产都实际存在且能够进入安装包，避免只检查示例入口。
const demo=JSON.parse(fs.readFileSync(path.join(root,'.grant-master/demo.json'),'utf8'));
for(const doc of demo.docs){
  const file=path.join(root,'.grant-master/projects/demo',doc.path);
  assert.equal(filter(file,root,path),true,doc.path);assert.ok(fs.statSync(file).size>0,doc.path);
}
assert.equal(fs.existsSync(path.join(root,'demo')),false);
assert.equal(fs.existsSync(path.join(root,'workbench/site/seed.json')),false);
console.log('PASS: runtime credentials excluded; workbench, Skill and PDF runtime included.');

// 公开入口只有 auto，固定检索资源与 MIT 来源随包发布。
assert.deepEqual(fs.readdirSync(path.join(root,'skills')).filter(n=>fs.existsSync(path.join(root,'skills',n,'SKILL.md'))),['auto']);
assert.equal(fs.existsSync(path.join(root,'agents')),false);
assert.equal(fs.existsSync(path.join(root,'references/research-providers')),false);
for(const file of ['references/academic-search/SKILL.md','references/academic-search/search-protocol.md','references/academic-search/LICENSE','references/academic-search/NOTICE.md','scripts/academic-search/oa-pdf-download.mjs']){
  assert.ok(fs.existsSync(path.join(root,file)),file);assert.ok(filter(path.join(root,file),root,path),file);
}
