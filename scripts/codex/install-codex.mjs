#!/usr/bin/env node
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const home = os.homedir();
const pluginName = 'grant-master';
const installRoot = path.join(home, 'plugins');
const installDir = path.join(installRoot, pluginName);
const agentsMarketplacePath = path.join(home, '.agents', 'plugins', 'marketplace.json');
const codexHome = process.env.CODEX_HOME || path.join(home, '.codex');
const codexConfigPath = process.env.CODEX_CONFIG || path.join(codexHome, 'config.toml');
const codexAgentsDir = path.join(codexHome, 'agents', pluginName);
const flags = new Set(process.argv.slice(2));
const allowPartialInstall = flags.has('--allow-partial');
let marketplaceName, cli;
const hookPath = path.join(home, '.grant-master', 'hook.json');
// 每次安装只给副本生成缓存标识，仓库的发布版本保持稳定。
const versionSuffix = `codex.${Date.now()}-${process.pid}`;


function log(message) {
  process.stdout.write(`${message}\n`);
}

function ensureDir(dir) {
  fs.mkdirSync(dir, { recursive: true });
}

function copyPlugin(destination) {
  fs.cpSync(repoRoot, destination, {
    recursive: true,
    dereference: true,
    filter(source) {
      const rel = path.relative(repoRoot, source);
      if (!rel) return true;
      const parts = rel.split(path.sep);
      // 根示例白名单与 Git 发布范围一致；运行状态、token 和用户课题不复制。
      if (parts[0] === '.grant-master') {
        if (parts.length === 1) return true;
        if (parts.length === 2 && ['README.md', 'demo.json'].includes(parts[1])) return true;
        if (parts[1] !== 'projects') return false;
        if (parts.length === 2) return true;
        if (parts[2] !== 'demo') return false;
        if (parts.length === 3) return true;
        if (parts.length === 4 && parts[3] === 'README.md') return true;
        return ['preparation', 'literature', 'scheme', 'outline', 'writing'].includes(parts[3])
          && !parts.slice(1).some(part => part.startsWith('.') || ['__pycache__', 'node_modules', 'methods'].includes(part));
      }
      // 安装只携带可发布资产，任何层级的运行资料和缓存都不进入插件。
      return !parts.some(part => ['.grant-master', '__pycache__', 'node_modules', 'runs'].includes(part))
        && !['.git', '.claude-plugin', 'papers', 'workflow', 'demo', 'tests', 'AGENTS.md'].includes(parts[0]);
    },
  });
}

function readJson(filePath, fallback) {
  if (!fs.existsSync(filePath)) return fallback;
  const content = fs.readFileSync(filePath, 'utf8').replace(/^\uFEFF/, '');
  return JSON.parse(content);
}

function writeJson(filePath, value) {
  ensureDir(path.dirname(filePath));
  fs.writeFileSync(filePath, `${JSON.stringify(value, null, 2)}\n`);
}

function installMarketplaceEntry() {
  const marketplace = readJson(agentsMarketplacePath, {
    name: 'personal',
    interface: { displayName: 'Personal' },
    plugins: [],
  });

  marketplace.name = marketplace.name || 'personal';
  marketplace.interface = marketplace.interface || { displayName: 'Personal' };
  marketplace.interface.displayName = marketplace.interface.displayName || 'Personal';
  marketplace.plugins = Array.isArray(marketplace.plugins) ? marketplace.plugins : [];

  const entry = {
    name: pluginName,
    source: {
      source: 'local',
      path: './plugins/grant-master',
    },
    policy: {
      installation: 'AVAILABLE',
      authentication: 'ON_INSTALL',
      products: ['CODEX'],
    },
    category: 'Productivity',
  };

  const index = marketplace.plugins.findIndex((plugin) => plugin?.name === pluginName);
  if (index >= 0) marketplace.plugins[index] = entry;
  else marketplace.plugins.push(entry);

  writeJson(agentsMarketplacePath, marketplace);
}

// 本插件不注册子 agent；升级时仅移除本插件已有的三条角色记录。
function removeCodexWorkers() {
  if (fs.existsSync(codexConfigPath)) {
    const original = fs.readFileSync(codexConfigPath, 'utf8');
    const cleaned = original.replace(/\r\n/g, '\n').replace(/(^|\n)\[agents\.grant_(?:searcher|digester|writer)\][\s\S]*?(?=\n\[|$)/g, '$1');
    if (cleaned !== original) fs.writeFileSync(codexConfigPath, cleaned);
  }
  for (const role of ['grant-searcher', 'grant-digester', 'grant-writer']) {
    fs.rmSync(path.join(codexAgentsDir, `${role}.toml`), { force: true });
  }
}

function runCommand(command, args, options = {}) {
  return spawnSync(command, args, {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true, timeout: 60000,
    ...options,
  });
}

function describeFailure(label, result) {
  const status = result.status === null ? 'not started' : `exit ${result.status}`;
  const error = result.error ? `${result.error.name}: ${result.error.message}` : '';
  const output = [result.stderr, result.stdout].filter(Boolean).join('\n').trim();
  return [`${label}: ${status}`, error, output].filter(Boolean).join('\n');
}

// Windows npm 的 codex.cmd 通过 PowerShell 调用，参数逐项引用，传递真实退出码。
function invokeCodex(candidate, args) {
  if (candidate.shell) {
    const quote = value => "'" + value.replaceAll("'", "''") + "'";
    return runCommand('powershell.exe', ['-NoProfile', '-Command',
      `& ${[candidate.command, ...args].map(quote).join(' ')}; exit $LASTEXITCODE`]);
  }
  return runCommand(candidate.command, args);
}

function preflight() {
  if (Number(process.versions.node.split('.')[0]) < 18) throw Error('需要 Node.js 18+。');
  const manifest = readJson(path.join(repoRoot, '.codex-plugin', 'plugin.json'));
  if (manifest?.name !== pluginName || !/^[A-Za-z0-9.+-]+$/.test(manifest.version || '')) throw Error('插件名称或版本无效。');
  const market = readJson(agentsMarketplacePath, {name:'personal', plugins:[]});
  if (!/^[A-Za-z0-9_-]+$/.test(market?.name || '') || !Array.isArray(market.plugins)) throw Error('个人市场名称或 plugins 列表无效。');
  marketplaceName = market.name;
  log(`安装宿主：${process.platform}；用户目录：${home}；Codex：${codexHome}`);
  log(`安装源目录：${installDir}；市场：${marketplaceName}`);
  if (process.platform === 'linux' && process.env.WSL_DISTRO_NAME) log('当前安装到 WSL Codex；Windows Desktop 用户请改用 Windows PowerShell 入口。');
  // 安装后的副本运行于当前宿主，因此检查本机 Python，而不是仅检查源码所在的 WSL。
  const pythonArgs = ['-c', 'import sys; print(sys.version.split()[0]); sys.exit(0 if sys.version_info >= (3,10) else 1)'];
  const python = (process.platform === 'win32' ? [['python', []], ['py', ['-3']]] : [['python3', []], ['python', []]])
    .find(([command,args]) => runCommand(command,[...args,...pythonArgs]).status === 0);
  if (!python) throw Error('当前安装宿主需要 Python 3.10+；Windows 与 WSL 的 Python 不共用。');
  log(`Python 3.10+：通过（${python[0]}）；Pandoc：${runCommand('pandoc',['--version']).status === 0 ? '可用' : '未找到，导出 Word 前安装即可'}`);
  const commands = process.env.CODEX_CLI_PATH ? [process.env.CODEX_CLI_PATH] : (process.platform === 'win32' ? ['codex.exe','codex'] : ['codex']);
  const candidates = commands.map(command => ({command, shell: process.platform === 'win32' && /\.(cmd|ps1)$/i.test(command)}));
  if (process.platform === 'win32' && !process.env.CODEX_CLI_PATH) candidates.push({command:'codex',shell:true});
  cli = candidates.find(candidate => invokeCodex(candidate,['plugin','add','--help']).status === 0);
  if (!cli && !allowPartialInstall) throw Error('未找到支持 plugin add 的 Codex CLI；请先安装 CLI，或显式使用 --allow-partial 仅准备插件文件。');
  log(`Codex CLI：${cli ? '可用' : '不可用，仅准备文件'}。`);
}

// 比较全部发布文件，而不只看版本号；多出的文件也视为缓存不一致。
function treeHashes(directory) {
  const files = {};
  function visit(current) {
    for (const item of fs.readdirSync(current,{withFileTypes:true})) {
      const file = path.join(current,item.name);
      if (item.isDirectory()) visit(file);
      else files[path.relative(directory,file)] = createHash('sha256').update(fs.readFileSync(file)).digest('hex');
    }
  }
  visit(directory); return files;
}
function verifyInstall(version, cache) {
  const result = invokeCodex(cli,['plugin','list','--json']);
  if (result.status !== 0) throw Error(describeFailure('安装结果查询失败',result));
  const item = JSON.parse(result.stdout).installed?.find(p => p.pluginId === `${pluginName}@${marketplaceName}`);
  if (!item?.enabled || item.version !== version) throw Error('Codex 未启用当前安装版本。');
  const expected = treeHashes(installDir), actual = treeHashes(cache);
  if (Object.keys(expected).length !== Object.keys(actual).length || Object.keys(expected).some(file => expected[file] !== actual[file])) throw Error('Codex 缓存文件与安装副本不一致。');
  log(`已验证 Codex 启用状态及 ${Object.keys(expected).length} 个文件：${cache}`);
}

// 安装时确定跨 Windows/WSL 的索引路径，逐轮 hook 无需启动子 shell。
function hookLocation() {
  const connection=readJson(path.join(repoRoot,'.grant-master','connection.json'),null);
  let feed=connection?.data ? path.join(connection.data,'change-feed.json') : path.join(home,'.grant-master','workbench','change-feed.json');
  const unc=repoRoot.replaceAll('\\','/').match(/^\/\/(?:wsl.localhost|wsl\$)\/([^/]+)/i);
  if(process.platform==='win32'&&unc&&!connection?.data){
    const result=spawnSync('wsl.exe',['-d',unc[1],'--','printenv','HOME'],{encoding:'utf8',windowsHide:true,timeout:10000});
    const linuxHome=result.stdout?.trim();
    if(result.status!==0||!linuxHome?.startsWith('/'))throw new Error('无法确定 WSL 用户目录，请先启动工作台后重新安装。');
    feed=`\\\\wsl.localhost\\${unc[1]}${linuxHome.replaceAll('/','\\')}\\.grant-master\\workbench\\change-feed.json`;
  }
  if(process.platform==='win32'&&unc&&connection?.data?.startsWith('/'))feed=`\\\\wsl.localhost\\${unc[1]}${connection.data.replaceAll('/','\\')}\\change-feed.json`;
  return {feed};
}

function main() {
  for (const flag of flags) if (!['--check', '--help', '--allow-partial'].includes(flag)) throw Error(`未知参数：${flag}`);
  if (flags.has('--help')) {
    log('用法：install-codex [--check] [--allow-partial]\n--check 只读预检；--allow-partial 允许仅准备文件，尚未激活不等于安装完成。'); return;
  }
  preflight();
  const hook = hookLocation();
  if (flags.has('--check')) { log('预检完成，未修改安装或配置。'); return; }
  // 在同一文件系统准备完整副本；复制失败不会触碰当前安装。
  ensureDir(installRoot);
  const staging = fs.mkdtempSync(path.join(installRoot,'.grant-master-install-'));
  const prepared = path.join(staging,'prepared'), backup = path.join(staging,'previous');
  const files = [...new Set([agentsMarketplacePath,hookPath,codexConfigPath,path.join(codexHome,'config.toml'),
    ...['grant-searcher','grant-digester','grant-writer'].map(role => path.join(codexAgentsDir,`${role}.toml`))])];
  const snapshots = files.map(file => [file,fs.existsSync(file) ? fs.readFileSync(file) : null]);
  let swapped = false, previous = false, committed = false, cache, ownCache = false;
  try {
    copyPlugin(prepared);
    const manifestPath = path.join(prepared,'.codex-plugin','plugin.json');
    const manifest = readJson(manifestPath);
    manifest.version = `${manifest.version.split('+')[0]}+${versionSuffix}`;
    writeJson(manifestPath,manifest);
    cache = path.join(codexHome,'plugins','cache',marketplaceName,pluginName,manifest.version);
    if (fs.existsSync(cache)) throw Error('本次缓存目录已存在，请重新运行安装器。');
    ownCache = true;
    if (fs.existsSync(installDir)) { fs.renameSync(installDir,backup); previous = true; }
    fs.renameSync(prepared,installDir); swapped = true;
    installMarketplaceEntry(); writeJson(hookPath,hook);
    let activated = false;
    if (cli) {
      const result = invokeCodex(cli,['plugin','add',`${pluginName}@${marketplaceName}`,'--json']);
      if (result.status !== 0) throw Error(describeFailure('Codex 激活失败',result));
      const installed = JSON.parse(result.stdout);
      if (installed.pluginId !== `${pluginName}@${marketplaceName}` || installed.version !== manifest.version ||
          typeof installed.installedPath !== 'string' || path.resolve(installed.installedPath) !== path.resolve(cache)) throw Error('Codex 安装回执的插件、版本或缓存路径不匹配。');
      verifyInstall(manifest.version,cache); activated = true;
    }
    if (activated) removeCodexWorkers();
    committed = true;
    log(activated ? '安装完成，当前缓存已逐文件验证。' : '仅完成文件准备，插件尚未激活。');
    if (!activated) log(`安装 Codex CLI 后重跑安装器，或在插件界面安装 ${pluginName}@${marketplaceName}。`);
    log('请审核并信任插件 hooks，再打开新会话。已运行的工作台后端不会自动重启。');
  } catch (error) {
    // 回退源和配置；只清理本次唯一版本的缓存，保留既有版本与项目资料。
    try {
      if (swapped) fs.rmSync(installDir,{recursive:true,force:true});
      if (previous) fs.renameSync(backup,installDir);
      for (const [file,content] of snapshots) {
        if (content === null) fs.rmSync(file,{force:true});
        else { ensureDir(path.dirname(file)); fs.writeFileSync(file,content); }
      }
      if (ownCache && fs.existsSync(cache)) fs.rmSync(cache,{recursive:true,force:true});
    } catch (restoreError) {
      throw Error(`${error.message}；自动恢复失败：${restoreError.message}。备份保留在 ${staging}`);
    }
    fs.rmSync(staging,{recursive:true,force:true});
    throw Error(`${error.message}；已恢复安装前文件与配置。`);
  } finally {
    if (committed) fs.rmSync(staging,{recursive:true,force:true});
  }
}

try {
  main();
} catch (error) {
  process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
  process.exitCode = 1;
}
