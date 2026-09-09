/* 隔离执行安装器：假 CLI 模拟注册和缓存，但复制、回退与校验使用真实文件操作。 */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const output=process.argv[2];if(!output)throw Error('请提供 runs/<任务>/tmp 下的隔离目录');
fs.mkdirSync(output,{recursive:true});const sandbox=fs.mkdtempSync(path.join(path.resolve(output),'installer-'));
const home=path.join(sandbox,'home'),source=path.join(sandbox,'source'),bin=path.join(sandbox,'bin');
for(const dir of [home,bin,path.join(source,'scripts/codex'),path.join(source,'.codex-plugin')])fs.mkdirSync(dir,{recursive:true});
for(const file of ['scripts/codex/install-codex.mjs','scripts/install-codex.ps1','scripts/install-codex.sh'])fs.copyFileSync(path.join(root,file),path.join(source,file));
fs.writeFileSync(path.join(source,'.codex-plugin/plugin.json'),JSON.stringify({name:'grant-master',version:'0.1.1'}));
fs.writeFileSync(path.join(source,'report.md'),'first');
// CLI stub 同时支持 help / add / list，可在写入后失败或损坏缓存。
const stub=path.join(bin,'fake.cjs');fs.writeFileSync(stub,`
const fs=require('node:fs'),path=require('node:path');
const home=process.env.USERPROFILE||process.env.HOME,base=process.env.CODEX_HOME,args=process.argv.slice(2);
if(args.includes('--help')){console.log('plugin add');process.exit(0);}
const record=path.join(base,'fake-installed.json');
if(args[1]==='list'){console.log(fs.readFileSync(record,'utf8'));process.exit(0);}
if(args[1]!=='add')process.exit(7);
const market=JSON.parse(fs.readFileSync(path.join(home,'.agents/plugins/marketplace.json')));
if(args[2]!=='grant-master@'+market.name)throw Error('错误市场名');
const source=path.join(home,'plugins/grant-master'),manifest=JSON.parse(fs.readFileSync(path.join(source,'.codex-plugin/plugin.json')));
const cache=path.join(base,'plugins/cache',market.name,'grant-master',manifest.version);fs.mkdirSync(path.dirname(cache),{recursive:true});fs.cpSync(source,cache,{recursive:true});
fs.writeFileSync(path.join(base,'config.toml'),'modified by cli');
fs.writeFileSync(record,JSON.stringify({installed:[{pluginId:args[2],version:manifest.version,enabled:true}]}));
if(process.env.FAKE_MODE==='fail')process.exit(9);
if(process.env.FAKE_MODE==='receipt'){console.log('{}');process.exit(0);}
if(process.env.FAKE_MODE==='corrupt')fs.writeFileSync(path.join(cache,'report.md'),'bad');
console.log(JSON.stringify({pluginId:args[2],version:manifest.version,installedPath:cache}));
`);
const quote=s=>"'"+s.replaceAll("'","'\\''")+"'";
const cli=path.join(bin,process.platform==='win32'?'fake.cmd':'fake');
fs.writeFileSync(cli,process.platform==='win32'?`@echo off\r\n"${process.execPath}" "${stub}" %*\r\n`:`#!/bin/sh\nexec ${quote(process.execPath)} ${quote(stub)} "$@"\n`);fs.chmodSync(cli,0o755);
const env={...process.env,PATH:path.dirname(process.execPath)+path.delimiter+process.env.PATH,HOME:home,USERPROFILE:home,CODEX_HOME:path.join(home,'.codex'),CODEX_CONFIG:path.join(home,'.codex/worker-config.toml'),CODEX_CLI_PATH:cli};
fs.mkdirSync(env.CODEX_HOME,{recursive:true});fs.writeFileSync(env.CODEX_CONFIG,'original worker config');fs.writeFileSync(path.join(env.CODEX_HOME,'config.toml'),'original cli config');
fs.mkdirSync(path.join(home,'.agents/plugins'),{recursive:true});fs.writeFileSync(path.join(home,'.agents/plugins/marketplace.json'),JSON.stringify({name:'custom-market',plugins:[{name:'other'}]}));
function run(args=[],extra={}){return spawnSync(process.execPath,[path.join(source,'scripts/codex/install-codex.mjs'),...args],{env:{...env,...extra},encoding:'utf8',timeout:120000});}
const install=path.join(home,'plugins/grant-master'),manifest=()=>JSON.parse(fs.readFileSync(path.join(install,'.codex-plugin/plugin.json')));
let result=run(['--check']);assert.equal(result.status,0,result.stderr);assert.equal(fs.existsSync(install),false);assert.equal(fs.existsSync(path.join(home,'.grant-master')),false);
result=run(['--help','--bad']);assert.notEqual(result.status,0);assert.equal(fs.existsSync(install),false);
result=run();assert.equal(result.status,0,result.stderr);const first=manifest().version;assert.match(first,/^0\.1\.1\+codex\./);assert.equal(JSON.parse(fs.readFileSync(path.join(source,'.codex-plugin/plugin.json'))).version,'0.1.1');
fs.writeFileSync(path.join(source,'report.md'),'second');result=run();assert.equal(result.status,0,result.stderr);const second=manifest().version;assert.notEqual(first,second);assert.equal(fs.readFileSync(path.join(install,'report.md'),'utf8'),'second');
const beforeActual=fs.readFileSync(path.join(env.CODEX_HOME,'config.toml'));
const beforeConfig=fs.readFileSync(env.CODEX_CONFIG),beforeMarket=fs.readFileSync(path.join(home,'.agents/plugins/marketplace.json')),beforeHook=fs.readFileSync(path.join(home,'.grant-master/hook.json'));
for(const mode of ['fail','corrupt','receipt']){result=run([],{FAKE_MODE:mode});assert.notEqual(result.status,0);assert.equal(manifest().version,second);assert.deepEqual(fs.readFileSync(env.CODEX_CONFIG),beforeConfig);assert.deepEqual(fs.readFileSync(path.join(env.CODEX_HOME,'config.toml')),beforeActual);assert.deepEqual(fs.readFileSync(path.join(home,'.agents/plugins/marketplace.json')),beforeMarket);assert.deepEqual(fs.readFileSync(path.join(home,'.grant-master/hook.json')),beforeHook);}
result=run(['--check'],{PATH:bin});assert.notEqual(result.status,0);assert.match(result.stderr,/Python 3.10/);assert.equal(manifest().version,second);
result=run([],{CODEX_CLI_PATH:path.join(bin,'missing')});assert.notEqual(result.status,0);assert.equal(manifest().version,second);
result=run(['--allow-partial'],{CODEX_CLI_PATH:path.join(bin,'missing')});assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/尚未激活/);assert.doesNotMatch(result.stdout,/安装完成/);
assert.deepEqual(fs.readdirSync(path.join(home,'plugins')),['grant-master']);
// 真实平台外层入口：未知参数必须透传并返回失败。
const wrapper=process.platform==='win32'?spawnSync('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',path.join(source,'scripts/install-codex.ps1'),'--bad'],{env,encoding:'utf8'}):spawnSync('bash',[path.join(source,'scripts/install-codex.sh'),'--bad'],{env,encoding:'utf8'});
assert.notEqual(wrapper.status,0);assert.match(wrapper.stderr,/未知参数/);
console.log('PASS：预检只读、未知参数、非默认市场、初装与更新、激活失败及缓存损坏回退、部分安装、外层退出码。');
console.log('隔离资料：'+sandbox);
