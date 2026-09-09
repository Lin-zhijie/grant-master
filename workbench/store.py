"""研究项目的唯一状态入口：元数据原子保存，正式正文直接来自项目文件。

单进程服务协调网页与 GPT。所有写操作经过同一把锁和版本校验；绕过接口
直接编辑文件也会被扫描发现，但不能获得发布接口的并发保护。
"""
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import providers
import change_log
import outline_rules
import units as writing_units
from pathlib import Path

STAGES = ['preparation', 'literature', 'scheme', 'outline', 'writing']
REQUIRED = [['preparation'], ['research-plan', 'perspective'], ['scheme'], ['outline'], ['manuscript', 'review', 'assembly', 'output']]
TEXT = {'.md', '.txt', '.json', '.yaml', '.yml', '.bib', '.csv'}
ALLOWED = TEXT | {'.pdf', '.docx'}


class Conflict(ValueError):
    """输入版本过期；调用者必须读取当前文件并合并。"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, data):
    """临时文件和目标位于同一目录，替换前刷新到磁盘。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.gm-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def bounded(root, relative):
    """路径和符号链接都必须留在已注册的项目目录内。"""
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts or any(p.startswith('.') for p in relative.parts):
        raise ValueError('只接受项目内非隐藏的相对路径。')
    root = Path(root).resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError('路径超出项目目录。')
    return target


def local_path(value):
    """只接受明确的本机绝对路径；WSL 同时接受 Windows 盘符和 UNC。"""
    value = str(value).strip()
    if os.name != 'nt' and (re.match(r'^[A-Za-z]:[\\/]', value) or value.startswith('\\\\')):
        result = subprocess.run(['wslpath', '-u', value], capture_output=True, text=True)
        if result.returncode:
            raise ValueError('无法转换 Windows 路径，请使用服务所在环境的绝对路径。')
        value = result.stdout.strip()
    path = Path(value).expanduser()
    if not value or not path.is_absolute():
        raise ValueError('请选择或填写完整的本地绝对路径。')
    return path.resolve()


def tree_digest(root):
    """流式核对整棵目录，包括历史文件；拒绝会随迁移改变含义的链接。"""
    result = {}
    for path in root.rglob('*'):
        if path.is_symlink():
            raise ValueError('项目含符号链接，请先处理链接后迁移。')
        key = path.relative_to(root).as_posix()
        if path.is_dir():
            result[key] = None
        elif path.is_file():
            checksum = hashlib.sha256()
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(1024*1024), b''):
                    checksum.update(block)
            result[key] = checksum.hexdigest()
        else:
            raise ValueError('项目含特殊文件，不能复制迁移。')
    return result


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w:-]{1,120}', value):
        raise ValueError('标识只能包含字母、数字、下划线、冒号和短横线。')
    return value


class Store:
    def __init__(self, workspace, data, seed=True):
        self.workspace = Path(workspace).resolve()
        self.data = Path(data).resolve()
        self.path = self.data / 'state.json'
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.signatures = {}
        self.read_receipts = {}
        self.user_operation = None
        self.state = json.loads(self.path.read_text('utf-8')) if self.path.exists() else {'version': 2, 'revision': 0, 'projects': [], 'questions': []}
        if self.state['version'] == 3:
            # 注册表只负责定位；项目进度、文档索引和回答从项目自身恢复。
            registry = self.state
            projects, questions = [], list(registry.get('questions', []))
            for item in registry['projects']:
                saved = json.loads((Path(item['root']) / '.grant-master-project.json').read_text('utf-8'))
                project = saved['project']
                project['root'] = item['root']
                projects.append(project)
                questions.extend(saved['questions'])
            self.state = dict(version=2, revision=registry['revision'], projects=projects, questions=questions)
        elif self.state['version'] != 2:
            raise ValueError('不支持此状态版本，请先迁移。')
        # 接入普通旧项目时也准备默认方法，不依赖用户重新创建项目。
        with self.lock:
            restored = False
            for project in self.state['projects']:
                if project.get('pendingUserChange'):
                    change_log.complete(project)
                    restored = True
            for project in self.state['projects']:
                if not project.get('deleted'):
                    selected = project.get('researchModule')
                    shared = providers.current()
                    if selected != shared:
                        # 保留来源迁移记录和全部研究资产；阅读凭据必须对应固定方法。
                        if selected:
                            project.setdefault('researchMethodHistory', []).append(copy.deepcopy(selected))
                        project.pop('methodReadRevision', None)
                        project['researchModule'] = shared
                        restored = True
            if restored:
                self.save()
        if seed and not self.path.exists():
            self.import_demo()
        elif seed:
            demo = next((p for p in self.state['projects'] if p.get('demo') and not p.get('deleted')), None)
            if demo and demo.get('bundleVersion') != 2:
                self.import_demo(demo)
        # 启动即重建快速索引，已有项目无需等下一次保存才能供 hook 查询。
        atomic(self.data / 'change-feed.json', json.dumps(change_log.feed(self.state), ensure_ascii=False).encode())

    def save(self):
        self.persisted_in_save = set()
        # 保存操作与待写日志同一次持久化；重启可恢复尚未落盘的事件。
        if self.user_operation:
            pid, kind, request, before = self.user_operation
            p = next((p for p in self.state['projects'] if p['id'] == pid), None)
            if p is not None:
                p['pendingUserChange'] = change_log.prepare(p, kind, request, before)
                self.user_operation = None
        self.state['revision'] += 1
        # 每个项目携带全部研究状态；中央书架只保存路径和工作区级选择事件。
        for project in self.state['projects']:
            payload = dict(project=project, questions=[q for q in self.state['questions'] if q['project'] == project['id']])
            atomic(Path(project['root']) / '.grant-master-project.json', json.dumps(payload, ensure_ascii=False, indent=2).encode())
            self.persisted_in_save.add(project['id'])
        registry = dict(version=3, revision=self.state['revision'],
                        projects=[dict(id=p['id'], root=p['root']) for p in self.state['projects']],
                        questions=[q for q in self.state['questions'] if q['project'] is None])
        atomic(self.path, json.dumps(registry, ensure_ascii=False, indent=2).encode())
        self.persisted_in_save.add(None)
        pending = [p for p in self.state['projects'] if p.get('pendingUserChange')]
        for p in pending:
            change_log.complete(p)
            payload = dict(project=p, questions=[q for q in self.state['questions'] if q['project'] == p['id']])
            atomic(Path(p['root']) / '.grant-master-project.json', json.dumps(payload, ensure_ascii=False).encode())
        feed = json.dumps(change_log.feed(self.state), ensure_ascii=False).encode()
        feed_path = self.data / 'change-feed.json'
        if not feed_path.exists() or feed_path.read_bytes() != feed:
            atomic(feed_path, feed)
        self.changed.notify_all()

    def project(self, pid, write=False):
        p = next((p for p in self.state['projects'] if p['id'] == pid and not p.get('deleted')), None)
        if not p:
            raise ValueError('项目不存在。')
        if write and p['archived']:
            raise ValueError('项目已归档，请先恢复。')
        return p

    def check_location(self, target, exclude=None):
        """项目与备份都不能重叠；仅保留已有隐藏托管目录的隔离规则。"""
        if target == self.data or self.data.is_relative_to(target) and target != self.workspace:
            raise ValueError('不能把工作台数据目录或其父目录作为项目位置。')
        for existing in self.state['projects']:
            roots = existing.get('retainedRoots', []) + ([] if existing['id'] == exclude else [existing['root']])
            for root in roots:
                other = Path(root).resolve()
                for child, parent in [(target, other), (other, target)]:
                    if child.is_relative_to(parent):
                        parts = child.relative_to(parent).parts
                        if not parts or parts[0] != '.grant-master':
                            raise ValueError('项目目录不能与已注册项目或保留备份重叠。')

    def create(self, name, pid=None, root=None, kind='自选项目', parent=None, target_words=10000, allocations=None):
        allocations = outline_rules.configure(target_words, allocations)
        name = str(name).strip()
        if not 2 <= len(name) <= 100:
            raise ValueError('项目名称应为 2–100 字。')
        pid = identifier(pid or uuid.uuid4().hex)
        if any(p['id'] == pid for p in self.state['projects']):
            raise ValueError('项目标识已存在。')
        if root and parent:
            raise ValueError('注册已有目录和选择新建位置不能同时使用。')
        target = local_path(root) if root else Path.home() / '.grant-master' / pid
        if root and not target.is_dir():
            raise ValueError('注册目录必须是已存在的本地目录。')
        if parent:
            folder = local_path(parent)
            if folder == Path.home() / '.grant-master':
                folder.mkdir(parents=True, exist_ok=True)
            if not folder.is_dir():
                raise ValueError('保存位置必须是已存在的父目录。')
            target = folder / pid
        self.check_location(target)
        if not root and target.exists():
            raise ValueError('目标目录已存在，请选择其他位置。')
        target.mkdir(parents=True, exist_ok=True)
        for stage in STAGES:
            bounded(target, stage).mkdir(exist_ok=True)
        p = dict(id=pid, name=name, type=kind, root=str(target), demo=False, archived=False,
                 created=time.strftime('%Y-%m-%d'), currentStage=0, completed=[False]*5,
                 references=[], docs=[], papers=[], wordTarget=target_words,
                 allocations=allocations,
                 writingUnits=[], reviewChecked=[], activity=[], status='idle', step='', checks={}, reviewRevision=None)
        p['outlineEnforced'] = True
        p['researchModule'] = providers.current()
        self.state['projects'].append(p)
        return p

    def relocate(self, p, a):
        """验证完成后切换位置；普通目录保留原件，Git worktree 交给 Git 移动。"""
        source = Path(p['root']).resolve()
        if a.get('base_root') != p['root']:
            raise Conflict('项目位置已变化，请刷新后重新选择。')
        if p['status'] in {'running', 'waiting'} or any(q['project'] == p['id'] and q['status'] == 'pending' for q in self.state['questions']):
            raise Conflict('请先停止当前研究或取消等待，再迁移项目。')
        parent = local_path(a['parent'])
        if not parent.is_dir() or not source.is_dir():
            raise ValueError('项目目录和目标父目录必须存在。')
        target = parent / source.name
        if target.exists() or target.is_relative_to(source) or source.is_relative_to(target):
            raise ValueError('目标目录已存在或与原目录重叠，请选择其他父目录。')
        if self.workspace.is_relative_to(source) or self.data.is_relative_to(source):
            raise ValueError('不能迁移工作台工作区或包含运行数据的目录。')
        self.check_location(target, exclude=p['id'])
        worktree = (source/'.git').is_file()
        if (source/'.git').is_dir():
            raise ValueError('主 Git 仓库不能通过项目迁移，请选择独立项目或 linked worktree。')
        old_state = copy.deepcopy(self.state)
        # ponytail: 迁移使用全局锁；大体量项目需要后台任务时再增加任务队列。
        if worktree:
            moved = subprocess.run(['git', '-C', str(source), 'worktree', 'move', str(source), str(target)], capture_output=True, text=True)
            if moved.returncode:
                raise ValueError('Git 无法移动该 worktree：'+moved.stderr.strip())
        else:
            before = tree_digest(source)
            shutil.copytree(source, target)
            if before != tree_digest(target) or before != tree_digest(source):
                raise Conflict('迁移时文件发生变化；原目录仍有效，新目录保留供检查。')
            p.setdefault('retainedRoots', []).append(str(source))
        p['root'] = str(target)
        try:
            self.save()
        except Exception:
            self.state = old_state
            if worktree:
                rollback = subprocess.run(['git', '-C', str(target), 'worktree', 'move', str(target), str(source)], capture_output=True, text=True)
                if rollback.returncode:
                    raise RuntimeError('状态保存失败且 Git 回退失败，文件在 '+str(target)+'；请停止编辑并恢复项目位置。')
            raise
        return dict(root=str(target), retainedRoot=None if worktree else str(source))

    def import_demo(self, existing=None):
        """从随插件发布的真实示例文件初始化；运行状态与发布索引分开保存。"""
        with self.lock:
            bundle = Path(__file__).resolve().parents[1] / '.grant-master'
            source = json.loads((bundle / 'demo.json').read_text('utf-8'))
            origin = bundle / 'projects/demo'
            target = Path(existing['root']) if existing else self.data / 'projects/demo'
            if existing:
                # 字数、论文元数据和模块选择也是用户资产，不能只保护正文。
                for key in ['wordTarget', 'allocations']:
                    if existing.get(key) not in [source.get(key), source.get('previousSettings', {}).get(key)]:
                        return
                def paper_settings(papers):
                    return [{k: str(v) for k, v in row.items() if k != 'pdfUrl'} for row in papers]
                allowed_papers = [paper_settings(source['papers']), paper_settings(source.get('previousSettings', {}).get('papers', []))]
                if paper_settings(existing.get('papers', [])) not in allowed_papers or existing.get('researchModule', {}).get('id') != 'academic-search':
                    return
                if existing.get('references') or any(q['project'] == existing['id'] and (q['status'] == 'pending' or self.unconsumed(q)) for q in self.state['questions']):
                    return
                for relative in [d['path'] for d in existing['docs']] + ['preparation/topic.md']:
                    path = bounded(target, relative)
                    hashes = {source.get('hashes', {}).get(relative), source.get('previousHashes', {}).get(relative)}
                    if not path.is_file() or digest(path.read_bytes()) not in hashes:
                        return
            # 先校验并读取完整资产，再建项目；索引仅提供位置，正文只来自文件。
            documents = [(d, bounded(origin, d['path']).read_bytes()) for d in source['docs']]
            topic = bounded(origin, 'preparation/topic.md').read_bytes()
            in_place = target.resolve() == origin.resolve()
            target.mkdir(parents=True, exist_ok=True)
            p = existing or self.create(source['name'], 'demo', kind=source['type'], root=target)
            p.update(demo=True, docs=[], completed=[False]*5, checks={}, currentStage=0, outlineEnforced=False)
            p['researchModule'] = providers.current()
            for doc, content in documents:
                if not in_place:
                    atomic(bounded(target, doc['path']), content)
                p['docs'].append(dict(doc, source=doc['path'], revision=digest(content), missing=False))
            p['papers'] = copy.deepcopy(source['papers'])
            for paper in p['papers']:
                if paper.get('pdfId'):
                    paper['pdfUrl'] = f'/api/asset?project={p["id"]}&id={paper["pdfId"]}'
            p['wordTarget'] = source['wordTarget']
            p['allocations'] = copy.deepcopy(source['allocations'])
            if not in_place:
                atomic(bounded(target, 'preparation/topic.md'), topic)
            p['topicRevision'] = digest(topic)
            # 只有发布成果的版本校验一致，才恢复其已审阅、已导出的证明。
            if source.get('unitPlan'):
                p['writingUnits'] = writing_units.plan(self, p, source['unitPlan'])
                p['unitPlanRevision'] = writing_units.revision([u['definitionRevision'] for u in p['writingUnits']])
                for u in p['writingUnits']:
                    if u['targetWords']:
                        writing_units.accept(self, p, u, self.doc(p, u['id'])['revision'], u['definitionRevision'], writing_units.evidence_versions(self, p, u))
                p['assemblyPlanRevision'] = p['unitPlanRevision']
                p['assemblyUnits'] = writing_units.versions(self, p)
                p['assemblyBaseline'] = self.doc(p, 'manuscript')['revision']
            exact = source.get('hashes') and all(digest(bounded(target, name).read_bytes()) == checksum for name, checksum in source['hashes'].items())
            if exact:
                p['reviewRevision'] = self.doc(p, 'manuscript')['revision']
                p['exportRevision'] = p['reviewRevision']
                p['exportArtifactRevision'] = self.doc(p, 'output')['revision']
                for stage in range(5):
                    self.finish(p, stage)
            p['bundleVersion'] = source.get('bundleVersion', 2)
            self.save()

    def doc(self, p, did):
        return next((d for d in p['docs'] if d['id'] == did), None)

    def path_for(self, p, d):
        return bounded(p['root'], d['path'])

    def invalidate(self, p, stage, review=True):
        if p.get('status') == 'complete':
            p['status'] = 'idle'
        p['completed'][stage:] = [False] * (5-stage)
        p['currentStage'] = next((i for i, done in enumerate(p['completed']) if not done), 4)
        p['checks'] = {k: v for k, v in p['checks'].items() if int(k) < stage}
        if review:
            p['reviewRevision'] = None
            p['reviewChecked'] = []
        # 问题引用的是发布时的资料版本；旧问题不能用新资料作答。
        for q in self.state['questions']:
            if q['project'] == p['id'] and q['status'] == 'pending' and self.dependencies(p, q['dependencies']) != q['dependencies']:
                q['status'] = 'superseded'
        if p['status'] == 'waiting' and not any(q['project'] == p['id'] and q['status'] == 'pending' for q in self.state['questions']):
            p['status'] = 'idle'

    def dependencies(self, p, ids):
        return {did: p.get('topicRevision') if did == 'topic' else (self.doc(p, did) or {}).get('revision') for did in ids}

    def publish(self, p, a):
        did = identifier(a['id'])
        if did == 'topic':
            raise ValueError('课题输入使用 brief 接口，topic 是保留标识。')
        stage = a.get('stage')
        if type(stage) is not int or stage not in range(5):
            raise ValueError('stage 必须是 0–4。')
        unit = next((u for u in p.get('writingUnits', []) if u['id'] == did and 'definitionRevision' in u), None)
        if unit and (stage != 4 or unit['targetWords'] == 0 or a.get('unit_revision') != unit['definitionRevision']):
            raise Conflict('发布单元必须使用当前 unit_revision；零字标题由组装生成。')
        d = self.doc(p, did)
        if unit and (a.get('evidence_revisions') or {}) != writing_units.evidence_versions(self, p, unit):
            raise Conflict('单元证据已变化，请读取最新证据版本。')
        if unit and not d:
            a = dict(a, path='writing/units/'+did+'.md')
        if d and stage != d['stage']:
            raise ValueError('已有资产不能在发布时改变阶段。')
        if d and a.get('base_revision') != d.get('revision'):
            raise Conflict('文档已变化，请读取最新版本并合并后发布。')
        if not d and a.get('base_revision') is not None:
            raise Conflict('新文档的 base_revision 必须为 null。')
        relative = d['path'] if d else a.get('path', f'{STAGES[stage]}/{did.replace(":", "-")}.md')
        path = bounded(p['root'], relative)
        if path.suffix.lower() not in ALLOWED:
            raise ValueError('仅支持 Markdown、文本、PDF 与 DOCX 等研究资料。')
        # 未注册文件也不能被首次发布静默覆盖；请先 scan/adopt。
        if not d and path.exists():
            raise Conflict('目标文件已存在，请先刷新索引后按版本发布。')
        if any(x['path'] == relative and x['id'] != did for x in p['docs']):
            raise ValueError('同一文件不能绑定多个资产。')
        if 'body' in a:
            if not isinstance(a['body'], str) or path.suffix.lower() not in TEXT:
                raise ValueError('文本发布必须使用文本类型文件。')
            content = a['body'].encode('utf-8')
        else:
            # 显式导入的本机文件复制进项目；正式文件仍由 bounded 隔离。
            source = local_path(a['source']) if Path(a['source']).is_absolute() or re.match(r'^[A-Za-z]:[\\/]', a['source']) else bounded(self.workspace, a['source'])
            if not source.is_file() or source.suffix.lower() not in ALLOWED or source.stat().st_size > 50 * 1024 * 1024:
                raise ValueError('来源文件类型或大小不支持。')
            content = source.read_bytes()
        # 校验必须先于写盘，失败不能留下被拒绝的正文。
        if unit:
            writing_units.check_body(unit, content.decode('utf-8'))
        if unit and not writing_units.word_count(content.decode('utf-8')):
            raise ValueError('正文单元必须包含实际内容，不能只有标题。')
        if len(content) > 50 * 1024 * 1024:
            raise ValueError('单个资料不能超过 50 MB。')
        if d:
            current = path.read_bytes() if path.exists() else b''
            if (digest(current) if path.exists() else None) != a.get('base_revision'):
                raise Conflict('磁盘文件已变化，请重新读取。')
            # 保存前版本供合并和恢复；历史文件不纳入正文扫描。
            if path.exists() and current != content:
                atomic(Path(p['root']) / 'history' / did.replace(':', '-') / (digest(current)+path.suffix), current)
        atomic(path, content)
        if not d:
            d = dict(id=did, path=relative, stage=stage, title=str(a.get('title', did)), source=relative)
            p['docs'].append(d)
        d.update(revision=digest(content), updated=time.strftime('%Y-%m-%d %H:%M:%S'), missing=False)
        if unit:
            writing_units.accept(self, p, unit, d['revision'], a['unit_revision'], a.get('evidence_revisions'))
        self.invalidate(p, d['stage'], review=d['id'] not in {'output', 'assembly'})
        return copy.deepcopy(d)

    def scan(self):
        """扫描约定阶段目录；统计量不变时不读内容，PDF 不被逐轮重新散列。"""
        with self.lock:
            modified = False
            for p in self.state['projects']:
                if p.get('deleted'):
                    continue
                for stage, directory in enumerate(STAGES):
                    folder = bounded(p['root'], directory)
                    for path in folder.rglob('*'):
                        if path.is_relative_to(Path(p['root']) / 'literature/methods'):
                            continue
                        if not path.is_file() or path.suffix.lower() not in ALLOWED:
                            continue
                        try:
                            relative = path.relative_to(Path(p['root'])).as_posix()
                            bounded(p['root'], relative)
                        except ValueError:
                            continue
                        if relative == 'preparation/topic.md':
                            continue
                        if not any(d['path'] == relative for d in p['docs']):
                            did = path.stem if re.fullmatch(r'[\w:-]{1,120}', path.stem) else digest(relative.encode())[:16]
                            if self.doc(p, did):
                                did = digest(relative.encode())[:16]
                            p['docs'].append(dict(id=did, title=path.stem, stage=stage, path=relative, source=relative, revision=None))
                            modified = True
                for d in p['docs']:
                    path = self.path_for(p, d)
                    stat = path.stat() if path.exists() else None
                    signature = (stat.st_mtime_ns, stat.st_size) if stat else None
                    key = (p['id'], d['id'])
                    if key in self.signatures and self.signatures[key] == signature:
                        continue
                    self.signatures[key] = signature
                    revision = digest(path.read_bytes()) if stat else None
                    if revision != d.get('revision'):
                        d.update(revision=revision, missing=stat is None)
                        self.invalidate(p, d['stage'], review=d['id'] not in {'output', 'assembly'})
                        modified = True
                topic = Path(p['root']) / 'preparation/topic.md'
                revision = digest(topic.read_bytes()) if topic.exists() else None
                if p.get('topicRevision') != revision:
                    p['topicRevision'] = revision
                    self.invalidate(p, 0)
                    modified = True
            if modified:
                self.save()

    @staticmethod
    def guidance_path(stage):
        """通用研究经验属于安装资产，网页与 AI 共用此路径。"""
        if stage not in STAGES:
            raise ValueError('未知研究阶段。')
        return Path(__file__).resolve().parents[1] / 'references/stages' / (stage + '.md')

    def reading_ready(self, p, paper):
        """阅读完成以项目内有效报告为准，登记论文不等于已经阅读。"""
        report = self.doc(p, paper['reportId'])
        if not report or not report.get('revision') or report.get('missing') or report['stage'] != 1:
            return False
        path = self.path_for(p, report)
        if path.suffix.lower() != '.md' or not path.is_file():
            return False
        text = path.read_text('utf-8').strip()
        return len(text) >= 80 and bool(re.search(r'^#{1,3} .+', text, re.M))

    def next_action(self, p):
        """依据有效成果确定唯一可推进位置；浏览其它页面不会改变研究进度。"""
        if all(p['completed']):
            return None
        stage = p['currentStage']
        tabs = ['preparation', 'research-plan', 'scheme', 'outline', 'manuscript']
        tab = tabs[stage]
        if stage == 0 and not p.get('topicRevision'):
            tab = 'brief'
        elif stage == 1 and self.doc(p, 'research-plan'):
            tab = 'papers' if not p['papers'] or any(not self.reading_ready(p, paper) for paper in p['papers']) else 'perspective'
        elif stage == 3 and not p.get('unitPlanRevision'):
            tab = 'units'
        elif stage == 4 and p.get('unitPlanRevision') and not writing_units.current(self, p):
            tab = 'units'
        elif stage == 4 and self.doc(p, 'manuscript'):
            tab = 'review' if p.get('reviewRevision') != self.doc(p, 'manuscript').get('revision') else 'assembly'
        tasks = {
            'units': '请读取完整大纲和单元计划；大纲阶段通过 plan-units 规划单元字数、论证任务、证据、段落安排与边界。正文阶段只继续未完成或待修订单元，发布时携带 unit_revision，按计划组装完整正文；人工合并后确认所涵盖的单元版本。',
            'brief': '请根据我的课题意图澄清目标和边界，协助完成课题说明与参考资料准备。',
            'preparation': '请读取课题说明和全部参考资料，完成或修订首轮分析，明确研究问题、可用条件和待确认事项。',
            'research-plan': '请根据首轮分析制定文献调研问题与检索计划，使用 Grant Master 固定学术检索方法。',
            'papers': '请执行本项目的文献调研计划，核验来源，将取得的论文原件保存到本项目，并形成逐篇阅读报告。',
            'perspective': '请综合已有文献和阅读报告，更新领域视角、证据缺口与可行研究方向，核对文献调研阶段是否完成。',
            'scheme': '请依据调研证据制定或修订完整研究方案，明确核心问题、技术路线、验证方法和风险。',
            'outline': '请结合完整方案、字数分配和模板，规划或修订完整大纲，明确各节论证任务和篇幅。',
            'manuscript': '请按已确认的大纲撰写或修订申请书，在本项目中发布组合后的完整 Markdown 正文。',
            'review': '请审阅当前完整正文，核查证据、逻辑和跨节一致性，修订并记录尚未解决的问题。',
            'assembly': '请核验完整正文的组装与审阅结果，生成本项目的最终交付文档并验证输出。',
        }
        prompt = (f'请使用 Grant Master 处理项目「{p["name"]}」（项目 ID：{p["id"]}，当前目录：{p["root"]}）。'
                  '先读取后端当前项目上下文并处理未接收的回答，项目路径变化时以最新位置为准。'
                  + tasks[tab] + '本次范围仅为上述工作；有前置缺口先解决，需要我决定时通过网页投递待办并等待。所有使用的资料及产物保存到项目目录。')
        return dict(stage=stage, tab=tab, prompt=prompt)

    def snapshot(self):
        with self.lock:
            self.scan()
            result = copy.deepcopy(self.state)
            result['defaultProjectParent'] = str(Path.home() / '.grant-master')
            result['questions'] = [self.event_view(q) for q in self.state['questions']]
            result['projects'] = [p for p in result['projects'] if not p.get('deleted')]
            for p in result['projects']:
                if p.get('unitPlanRevision'):
                    p['writingUnits'] = writing_units.views(self, p)
                p['assemblyCurrent'] = writing_units.current(self, p)
                p['outlineStatus'] = outline_rules.status(self, p)
                p['nextAction'] = self.next_action(p)
                topic = Path(p['root']) / 'preparation/topic.md'
                p['topic'] = topic.read_text('utf-8') if topic.exists() else ''
                p['questions'] = [q for q in result['questions'] if q['project'] == p['id']]
                for d in p['docs']:
                    path = self.path_for(p, d)
                    d['body'] = path.read_text('utf-8-sig', errors='replace') if path.exists() and path.suffix.lower() in TEXT else ''
                    d['url'] = f'/api/asset?project={p["id"]}&id={d["id"]}&revision={d.get("revision", "")}'
            return result

    def context(self, pid=None):
        with self.lock:
            self.scan()
            if not pid:
                return dict(projects=[dict(id=p['id'], name=p['name'], root=p['root']) for p in self.state['projects'] if not p.get('deleted')],
                            questions=[self.event_view(q) for q in self.state['questions'] if q['project'] is None and q['status'] == 'pending'],
                            responses=[self.event_view(q) for q in self.state['questions'] if q['project'] is None and self.unconsumed(q)])
            p = copy.deepcopy(self.project(pid))
            p['questions'] = [self.event_view(q) for q in self.state['questions'] if q['project'] == pid and q['status'] == 'pending']
            p['responses'] = [self.event_view(q) for q in self.state['questions'] if q['project'] == pid and self.unconsumed(q)]
            module = p.get('researchModule')
            if module:
                p['researchInstructions'] = module['entryPath']
            p['topicPath'] = str(Path(p['root']) / 'preparation/topic.md')
            if p.get('unitPlanRevision'):
                p['writingUnits'] = writing_units.views(self, p)
            p['assemblyCurrent'] = writing_units.current(self, p)
            p['outlineStatus'] = outline_rules.status(self, p)
            p['nextUnit'] = next((u for u in p['writingUnits'] if u.get('status') != 'written'), None) if p.get('unitPlanRevision') else None
            p['nextRequired'] = REQUIRED[p['currentStage']]
            p['nextAction'] = self.next_action(p)
            p['stageGuidance'] = {stage: str(self.guidance_path(stage)) for stage in STAGES}
            return p

    @staticmethod
    def unconsumed(q):
        return q['status'] in {'answered', 'rejected'} and not q.get('consumed')

    def form_snapshot(self, q):
        """表单提交绑定磁盘保存版本，填写本身不会把这个事件作废。"""
        if q.get('form') == 'project':
            return [p['id'] for p in self.state['projects'] if not p.get('deleted') and not p['archived']]
        p = self.project(q['project'])
        form = q.get('form')
        if form == 'brief':
            return p.get('topicRevision')
        if form == 'allocation':
            return dict(target=p['wordTarget'], rows=p['allocations'])
        if form == 'references':
            return {r['id']: (self.doc(p, r['id']) or {}).get('revision') for r in p['references']}
        return (self.doc(p, q.get('document')) or {}).get('revision')

    def event_view(self, q):
        result = copy.deepcopy(q)
        project = next((p for p in self.state['projects'] if p['id'] == q['project'] and not p.get('deleted')), None)
        if q.get('kind') == 'form' and (q['project'] is None or project):
            result['formRevision'] = digest(json.dumps(self.form_snapshot(q), sort_keys=True).encode())
        if project and q['status'] in {'answered', 'rejected'}:
            result['basisChanged'] = self.dependencies(project, q['dependencies']) != q['dependencies']
            # 表单目标未列入冻结依赖，但提交之后的改动仍需在恢复时重新核对。
            if q.get('kind') == 'form' and q['status'] == 'answered':
                result['basisChanged'] |= (q.get('answer') or {}).get('form_revision') != result.get('formRevision')
        return result

    def ask(self, p, a):
        qid = identifier(a.get('id') or uuid.uuid4().hex)
        title, options = a.get('title'), a.get('options', [])
        if not isinstance(title, str) or not 1 <= len(title) <= 4000 or not isinstance(options, list):
            raise ValueError('请提供事项标题和选项数组。')
        # 数量由请求体大小约束；业务不限制选项个数，ID 保证同名选项可区分。
        ids = []
        for option in options:
            if isinstance(option, str) and 0 < len(option) <= 1000:
                ids.append(option)
            elif isinstance(option, dict) and set(option) <= {'id', 'label', 'description'} and isinstance(option.get('label'), str) and 0 < len(option['label']) <= 1000 and isinstance(option.get('description', ''), str):
                ids.append(identifier(option.get('id')))
            else:
                raise ValueError('选项需要文本或 id、label、description 对象。')
        if len(ids) != len(set(ids)):
            raise ValueError('选项 ID 不能重复。')
        kind, form = a.get('kind', 'decision'), a.get('form')
        if kind not in {'decision', 'form', 'review'} or a.get('selection', 'single') not in {'single', 'multiple'}:
            raise ValueError('事件类型或选择方式无效。')
        if kind == 'form' and form not in {'project', 'brief', 'references', 'allocation', 'document'}:
            raise ValueError('请指定受支持的表单。')
        if (p is None) != (kind == 'form' and form == 'project'):
            raise ValueError('未绑定项目时只能投递选择项目的表单事件。')
        if form == 'document':
            identifier(a.get('document'))
        for field in ['explanation', 'context']:
            if not isinstance(a.get(field, ''), str) or len(a.get(field, '')) > 20000:
                raise ValueError('解释与背景必须为文本。')
        deps = copy.deepcopy(a.get('dependencies', {}))
        if not isinstance(deps, dict):
            raise ValueError('dependencies 必须为对象。')
        if kind == 'form':
            deps.pop('topic' if form == 'brief' else a.get('document'), None)
            if form == 'references' and p:
                deps = {k:v for k,v in deps.items() if k not in {r['id'] for r in p['references']}}
        if (self.dependencies(p, deps) if p else {}) != deps:
            raise Conflict('提问引用的文档版本已过期。')
        payload = dict(project=p['id'] if p else None, title=title, options=options, dependencies=deps, kind=kind,
                       explanation=a.get('explanation', ''), context=a.get('context', ''), selection=a.get('selection', 'single'), form=form, document=a.get('document'))
        existing = next((q for q in self.state['questions'] if q['id'] == qid), None)
        if existing:
            defaults = dict(kind='decision', explanation='', context='', selection='single')
            if any(existing.get(k, defaults.get(k)) != v for k,v in payload.items()):
                raise Conflict('事件 ID 已用于不同的事项，请使用新的 ID。')
            return self.event_view(existing)
        q = dict(id=qid, **payload, status='pending', answer=None, stage=p['currentStage'] if p else None,
                 created=time.time(), consumed=False, eventRevision=digest(json.dumps(payload, sort_keys=True).encode()))
        self.state['questions'].append(q)
        if p:
            p['status'] = 'waiting'
        return self.event_view(q)

    def question(self, qid):
        q = next((q for q in self.state['questions'] if q['id'] == qid), None)
        if not q:
            raise ValueError('事件不存在。')
        return q

    def answer(self, qid, a):
        q = self.question(qid)
        p = self.project(q['project'], write=True) if q['project'] else None
        if q['status'] != 'pending':
            if q['status'] in {'answered', 'rejected'} and q['answer'] == a:
                return self.event_view(q)
            raise Conflict('事件已处理、撤销或依据已变化，请查看历史。')
        if p and self.dependencies(p, q['dependencies']) != q['dependencies']:
            raise Conflict('问题依据已变化，请等待 GPT 重新提问。')
        if not isinstance(a, dict) or set(a)-{'choice','choices','text','disposition','event_revision','form_revision','project'} or not isinstance(a.get('text'), str) or len(a['text']) > 20000:
            raise ValueError('回答格式不正确。')
        if 'event_revision' in a and a['event_revision'] != q.get('eventRevision'):
            raise Conflict('事件版本已变化，请重新查看。')
        disposition = a.get('disposition', 'submit')
        choices = a.get('choices', [a['choice']] if a.get('choice') is not None else [])
        ids = [o if isinstance(o, str) else o['id'] for o in q['options']]
        if disposition not in {'submit', 'reject'} or not isinstance(choices, list) or any(not isinstance(c, str) or c not in ids for c in choices) or len(set(choices)) != len(choices):
            raise ValueError('请选择该事件提供的有效选项。')
        if q.get('selection', 'single') == 'single' and len(choices) > 1:
            raise ValueError('此事件只允许单选。')
        if disposition == 'submit' and q.get('kind') == 'form':
            current = self.event_view(q)['formRevision']
            if a.get('form_revision') != current:
                raise Conflict('表单保存版本已变化，请查看已保存内容后再次提交。')
            snapshot = self.form_snapshot(q)
            if q['form'] == 'project':
                if a.get('project') not in snapshot:
                    raise ValueError('请选择一个未归档的项目。')
            elif q['form'] == 'brief':
                topic = Path(p['root'])/'preparation/topic.md'
                if not topic.exists() or len(topic.read_text('utf-8').strip()) < 10:
                    raise ValueError('请先保存完整的课题说明。')
            elif q['form'] == 'document' and not snapshot:
                raise ValueError('请先保存要求的文档。')
            elif q['form'] == 'references' and not snapshot and not a['text'].strip():
                raise ValueError('请添加参考资料，或在意见中说明暂无资料。')
        elif disposition == 'submit' and not choices and not a['text'].strip():
            raise ValueError('请选择选项或填写自己的意见。')
        q.update(status='rejected' if disposition == 'reject' else 'answered', answer=copy.deepcopy(a), answered=time.time(),
                 answerRevision=digest(json.dumps(a, sort_keys=True).encode()), consumed=False)
        if p and p['status'] not in {'paused', 'cancelled'}:
            p['status'] = 'waiting' if any(x['project'] == p['id'] and x['status'] == 'pending' for x in self.state['questions']) else 'idle'
        return self.event_view(q)

    def ack(self, qid, a):
        """AI 保存处理摘要后确认消费；读取与停止进程不会吞掉回答。"""
        q = self.question(qid)
        if q['status'] not in {'answered', 'rejected'} or a.get('answer_revision') != q.get('answerRevision'):
            raise Conflict('请确认当前已提交响应的版本。')
        summary = a.get('summary')
        if not isinstance(summary, str) or not 1 <= len(summary.strip()) <= 4000:
            raise ValueError('请记录用户意见的处理决定和下一步。')
        if q.get('consumed'):
            if q.get('resolution') != summary:
                raise Conflict('此响应已记录不同的处理决定。')
            return self.event_view(q)
        q.update(consumed=True, consumedAt=time.time(), resolution=summary)
        return self.event_view(q)

    def wait(self, qid, timeout):
        with self.changed:
            deadline = time.monotonic() + min(max(timeout, 0), 25)
            while self.question(qid)['status'] == 'pending' and not getattr(self, 'stop', threading.Event()).is_set():
                q = self.question(qid)
                if q['project'] and self.project(q['project'])['status'] == 'paused':
                    return dict(self.event_view(q), waitState='paused')
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    break
                self.changed.wait(min(remaining, .5))
            return self.event_view(self.question(qid))

    def finish(self, p, stage):
        if type(stage) is not int or stage != p['currentStage']:
            raise ValueError('只能验证当前阶段。')
        missing = [did for did in REQUIRED[stage] if not (self.doc(p, did) or {}).get('revision') or self.path_for(p, self.doc(p, did)).stat().st_size == 0]
        if missing:
            raise ValueError('阶段缺少有效资产：'+', '.join(missing))
        for did in REQUIRED[stage]:
            d = self.doc(p, did)
            if d['path'].endswith('.md'):
                text = self.path_for(p, d).read_text('utf-8').strip()
                if len(text) < 80 or not re.search(r'^#{1,3} .+', text, re.M) or re.search(r'待填写|待撰写|演示草稿', text):
                    raise ValueError('核心报告缺少正文或含占位内容：'+did)
        if any((q['project'] == p['id'] or q['project'] is None and (q.get('answer') or {}).get('project') == p['id']) and (q['status'] == 'pending' or self.unconsumed(q)) for q in self.state['questions']):
            raise ValueError('还有未回答或 AI 尚未确认处理的事件。')
        if stage == 0 and (not (Path(p['root']) / 'preparation/topic.md').exists() or len((Path(p['root']) / 'preparation/topic.md').read_text('utf-8').strip()) < 10):
            raise ValueError('请先保存研究目标。')
        if stage == 1:
            if not p['papers']:
                raise ValueError('文献调研需要登记论文与阅读证据。')
            if any(not (self.doc(p, x['reportId']) or {}).get('revision') for x in p['papers']):
                raise ValueError('每篇入选论文都需要阅读报告（缺全文时须说明证据范围）。')
            for paper in p['papers']:
                if not self.reading_ready(p, paper):
                    raise ValueError('论文阅读报告没有有效正文：'+paper['title'])
        if stage == 3:
            if p.get('outlineEnforced') and not outline_rules.status(self, p)['consistent']:
                raise ValueError('大纲与权威目录/字数不一致，请回到 Codex 重新规划大纲。')
            if not p.get('unitPlanRevision'):
                raise ValueError('请先规划写作单元，再确认大纲。')
            writing_units.plan(self, p, p['writingUnits'])
        if stage == 4 and not writing_units.current(self, p):
            raise ValueError('单元计划或稿件已变化，请重新组装或确认合并后再交付。')
        if stage == 3 and sum(x['words'] for x in p['allocations']) != p['wordTarget']:
            raise ValueError('大纲字数分配之和不等于目标。')
        if stage == 4 and (p['reviewRevision'] != self.doc(p, 'manuscript')['revision'] or p.get('exportRevision') != self.doc(p, 'manuscript')['revision'] or p.get('exportArtifactRevision') != self.doc(p, 'output')['revision']):
            raise ValueError('需要对当前正文执行审阅并通过 export 生成交付文件。')
        p['completed'][stage] = True
        p['checks'][str(stage)] = {d['id']: d['revision'] for d in p['docs'] if d['stage'] == stage}
        p['currentStage'] = min(stage+1, 4)
        p['status'] = 'complete' if all(p['completed']) else 'idle'
        return dict(completed=p['completed'], currentStage=p['currentStage'])

    def assemble(self, p, a):
        """只组装用户指定顺序；发生全文编辑时保留候选，禁止覆盖人工稿。"""
        plan = writing_units.ready(self, p) if p.get('unitPlanRevision') else None
        expected = [u['id'] for u in plan] if plan else None
        units = a.get('units', expected or [])
        if not units or len(set(units)) != len(units) or expected is not None and units != expected:
            raise ValueError('必须按计划顺序组装全部单元，不得缺项或重排。')
        parts = []
        for did in units:
            unit = next((u for u in (plan or []) if u['id'] == did), None)
            if unit and unit['targetWords'] == 0:
                parts.append('#' * unit['headingLevel'] + ' ' + unit['title'])
                continue
            d = self.doc(p, did)
            if not d or d['stage'] != 4 or not d.get('revision'):
                raise ValueError('写作单元不存在或不属于正文阶段。')
            parts.append(self.path_for(p, d).read_text('utf-8'))
        text = '\n\n'.join(x.strip() for x in parts)+'\n'
        if plan:
            writing_units.check_manuscript(p, text)
        current = self.doc(p, 'manuscript')
        if current and current['revision'] != p.get('assemblyBaseline'):
            candidate = Path(p['root']) / 'candidates/manuscript.md'
            atomic(candidate, text.encode())
            raise Conflict('全文已有修改，组装候选保存在 '+str(candidate)+'；请基于当前正文合并后 publish。')
        result = self.publish(p, dict(id='manuscript', title='完整正文', stage=4, body=text, base_revision=current['revision'] if current else None))
        p['assemblyBaseline'] = result['revision']
        if plan:
            p['assemblyPlanRevision'] = p['unitPlanRevision']
            p['assemblyUnits'] = writing_units.versions(self, p)
        else:
            p['writingUnits'] = [dict(id=did, title=self.doc(p, did)['title'], hasFile=True) for did in units]
        return result

    def read_updates(self, pid, kind, after=None, agent=False):
        """读接口不消费记录；AI 回执只认可本次实际返回的项目和版本。"""
        with self.lock:
            if any(p.get('pendingUserChange') for p in self.state['projects']):
                self.save()
            p = self.project(pid)
            if kind == 'changes':
                start = p.get('changesReadRevision', 0)
                if agent and after is not None and after != start:
                    raise Conflict('AI 必须从已读游标继续读取，不能跳过未读记录。')
                result = change_log.read(p, start if after is None else after)
                version = result['cursor']
            else:
                selected = providers.current()
                body = providers.instructions()
                version = digest((selected['id'] + selected['revision'] + body).encode())
                result = dict(method=selected, body=body, revision=version)
            if agent:
                receipt = uuid.uuid4().hex
                # 每项目每种读取只保留最后一张凭据，失效后重读即可。
                self.read_receipts[(pid, kind)] = (receipt, version)
                result['receipt'] = receipt
            return result

    def action(self, pid, kind, a, human=False):
        """集中保存用户事件，并在 AI 写成果之前检查未读修改和方法依据。"""
        with self.lock:
            # 完成上次待写日志后才接新操作；外部扫描不属于此次用户保存。
            if any(p.get('pendingUserChange') for p in self.state['projects']):
                self.save()
            self.scan()
            if kind in {'read-changes', 'read-method'}:
                if human:
                    raise PermissionError('阅读回执只能由 AI 提交。')
                channel = kind.removeprefix('read-')
                receipt = self.read_receipts.get((pid, channel))
                if not receipt or receipt[0] != a.get('receipt'):
                    raise Conflict('阅读凭据失效，请重新读取。')
                p = self.project(pid)
                if channel == 'changes':
                    if receipt[1] > p.get('userRevision', 0):
                        raise Conflict('读取范围超过当前记录。')
                    p['changesReadRevision'] = max(p.get('changesReadRevision', 0), receipt[1])
                else:
                    current = self.read_updates(pid, 'method')['revision']
                    if current != receipt[1]:
                        raise Conflict('方法内容已变化，请重新读取。')
                    p['methodReadRevision'] = current
                del self.read_receipts[(pid, channel)]
                self.save()
                return dict(read=receipt[1])
            writes = {'publish','paper','plan-units','unit-progress','revise-units','assemble','confirm-assembly','finish','review','export','brief','allocate'}
            if not human and pid and kind in writes:
                p = self.project(pid)
                if p.get('userRevision', 0) > p.get('changesReadRevision', 0):
                    raise Conflict('有尚未读取的用户修改，请先运行 gm changes --project ' + pid)
                literature = kind == 'paper' or kind == 'publish' and (a.get('stage') == 1 or (self.doc(p,a.get('id')) or {}).get('stage') == 1) or kind == 'finish' and a.get('stage') == 1
                if literature and p.get('methodReadRevision') != self.read_updates(pid, 'method')['revision']:
                    raise Conflict('请先运行 gm method 读取当前调研方法并遵循其说明。')
            if human and kind in change_log.TITLES:
                if kind == 'create':
                    a = dict(a, id=a.get('id') or uuid.uuid4().hex)
                    pid = a['id']
                    before = None
                else:
                    before = change_log.snapshot(self.project(pid))
                self.user_operation = (pid, kind, copy.deepcopy(a), before)
            try:
                result = self._action(pid, kind, a, human)
                if self.user_operation:
                    self.save()
                return result
            finally:
                self.user_operation = None

    def _action(self, pid, kind, a, human=False):
        """公共变更入口。服务端决定可写字段，浏览器不能提交整份状态。"""
        with self.lock:
            before = copy.deepcopy(self.state)
            if kind == 'create':
                result = self.create(a['name'], a.get('id'), a.get('root'), a.get('type', '自选项目'), a.get('parent'), a.get('target', 10000), a.get('allocations'))
            elif kind in {'answer', 'ack', 'receive'}:
                q = self.question(a['id'])
                if q['project'] != pid:
                    raise ValueError('事件不属于当前项目。')
                if kind == 'answer':
                    if not human:
                        raise PermissionError('回答接口只接受网页用户操作。')
                    result = self.answer(a['id'], a['answer'])
                else:
                    if human:
                        raise PermissionError('处理确认只能由 AI 执行。')
                    if kind == 'receive':
                        if q['status'] not in {'answered', 'rejected'} or a.get('answer_revision') != q.get('answerRevision'):
                            raise Conflict('接收回执版本不匹配。')
                        q.setdefault('receivedAt', time.time())
                        result = self.event_view(q)
                    else:
                        result = self.ack(a['id'], a)
            elif kind == 'ask' and not pid:
                if human:
                    raise PermissionError('事件只能由 AI 投递。')
                result = self.ask(None, a)
            else:
                p = self.project(pid, write=kind not in {'archive', 'delete', 'relocate'})
                if not human and p['status'] in {'cancelled', 'paused'} and kind not in {'progress', 'cancel', 'pause', 'archive', 'delete', 'relocate'}:
                    raise Conflict('当前运行已取消，用户明确恢复后调用 progress 再继续。')
                result = None
                if kind == 'plan-units':
                    if a.get('base_revision') != p.get('unitPlanRevision'):
                        raise Conflict('单元计划已变化，请重新读取后修改。')
                    rows = writing_units.plan(self, p, a.get('units'), enforce_budget=not human)
                    budget_changed = p.get('unitBudgetRevision') != outline_rules.revision(p)
                    p['unitBudgetRevision'] = None if human else outline_rules.revision(p)
                    plan_revision = writing_units.revision([u['definitionRevision'] for u in rows])
                    if budget_changed or plan_revision != p.get('unitPlanRevision'):
                        p.update(writingUnits=rows, unitPlanRevision=plan_revision)
                        self.invalidate(p, 3)
                        self.save()
                    return dict(revision=p['unitPlanRevision'], units=writing_units.views(self, p))
                if kind in {'unit-progress', 'revise-units'}:
                    ids = a.get('units', []) if kind == 'revise-units' else [a.get('id')]
                    selected = [u for u in p.get('writingUnits', []) if u['id'] in ids and 'definitionRevision' in u]
                    if not ids or len(selected) != len(ids) or any(u['targetWords'] == 0 for u in selected):
                        raise ValueError('请选择有效正文单元，标题单元无需写作。')
                    if kind == 'revise-units' and not str(a.get('reason', '')).strip():
                        raise ValueError('请说明单元返修原因。')
                    for u in selected:
                        if kind == 'revise-units':
                            u.update(revisionRequested=True, note=str(a['reason']), workState='')
                        elif a.get('status') == 'written':
                            writing_units.accept(self, p, u, a.get('revision'), a.get('unit_revision'), a.get('evidence_revisions'))
                        elif a.get('status') in {'writing', 'blocked'}:
                            if a.get('unit_revision') != u['definitionRevision']:
                                raise Conflict('单元计划已变化。')
                            u.update(workState=a['status'], note=str(a.get('note', '')))
                        else:
                            raise ValueError('单元状态必须为 writing、blocked 或 written。')
                    self.invalidate(p, 4)
                    self.save()
                    return writing_units.views(self, p)
                if kind == 'confirm-assembly':
                    writing_units.ready(self, p)
                    manuscript = self.doc(p, 'manuscript')
                    if not manuscript or a.get('revision') != manuscript.get('revision') or a.get('plan_revision') != p.get('unitPlanRevision') or a.get('unit_revisions') != writing_units.versions(self, p):
                        raise Conflict('全文、计划或单元版本已变化，请核对合并内容。')
                    writing_units.check_manuscript(p, self.path_for(p, manuscript).read_text('utf-8'))
                    p.update(assemblyPlanRevision=p['unitPlanRevision'], assemblyUnits=a['unit_revisions'], assemblyBaseline=manuscript['revision'])
                    self.invalidate(p, 4)
                    self.save()
                    return dict(revision=manuscript['revision'])
                if kind == 'relocate':
                    return self.relocate(p, a)
                if kind in {'archive', 'delete'}:
                    if p['status'] in {'running', 'waiting'}:
                        raise ValueError('请先取消当前运行，再归档或移除项目。')
                    p['archived'] = not p['archived'] if kind == 'archive' else True
                    if kind == 'delete':
                        p['deleted'] = True
                elif kind == 'brief':
                    if a.get('base_revision') != p.get('topicRevision'):
                        raise Conflict('课题已变化，请读取最新版本。')
                    atomic(Path(p['root']) / 'preparation/topic.md', str(a['body']).encode())
                    p['topicRevision'] = digest(str(a['body']).encode())
                    self.invalidate(p, 0)
                    result = dict(revision=p['topicRevision'])
                elif kind == 'publish':
                    result = self.publish(p, a)
                    if not human and self.doc(p, a['id'])['stage'] == 1:
                        self.doc(p, a['id'])['methodBasis'] = p.get('methodReadRevision')
                    if a['id'] == 'outline':
                        p['outlineBasis'] = a.get('outline_revision')
                elif kind == 'ask':
                    if human:
                        raise PermissionError('问题由 GPT 投递。')
                    result = self.ask(p, a)
                elif kind == 'pause':
                    p['status'] = 'paused'
                elif kind == 'cancel':
                    for q in self.state['questions']:
                        if q['project'] == pid and q['status'] == 'pending':
                            q['status'] = 'cancelled'
                    p['status'] = 'cancelled'
                elif kind == 'progress':
                    p['status'] = 'running'
                    p['step'] = str(a.get('step', ''))[:500]
                elif kind == 'finish':
                    result = self.finish(p, a['stage'])
                elif kind == 'review':
                    if not writing_units.current(self, p):
                        raise Conflict('单元稿件已变化，请先组装或确认人工合并。')
                    if not self.doc(p, 'review') or a.get('revision') != (self.doc(p, 'manuscript') or {}).get('revision') or a.get('passed') is not True:
                        raise Conflict('审阅报告、正文版本或审阅结果不满足要求。')
                    p['reviewRevision'] = a['revision']
                elif kind == 'assemble':
                    result = self.assemble(p, a)
                elif kind == 'export':
                    if not writing_units.current(self, p):
                        raise Conflict('单元稿件已变化，当前全文尚未同步。')
                    from export import convert
                    manuscript = self.doc(p, 'manuscript')
                    if not manuscript or p.get('reviewRevision') != manuscript['revision']:
                        raise Conflict('必须审阅当前正文后才可导出。')
                    template_doc = next((self.doc(p, r['id']) for r in p['references'] if r['name'] == 'Template.docx'), None)
                    content, template = convert(self.path_for(p, manuscript), p['root'], self.path_for(p, template_doc) if template_doc else None)
                    output = self.doc(p, 'output')
                    output_path = self.path_for(p, output) if output else bounded(p['root'], 'writing/proposal.docx')
                    if output and output_path.exists() and output.get('revision'):
                        atomic(Path(p['root']) / 'history/output' / (output['revision']+'.docx'), output_path.read_bytes())
                    atomic(output_path, content)
                    if not output:
                        output = dict(id='output', title='申请书 Word 文档', stage=4, path='writing/proposal.docx', source='Pandoc')
                        p['docs'].append(output)
                    output.update(revision=digest(content), missing=False)
                    p['exportRevision'] = manuscript['revision']
                    p['exportArtifactRevision'] = output['revision']
                    result = dict(path=str(output_path), revision=output['revision'], manuscript_revision=manuscript['revision'], reference=template)
                elif kind == 'allocate':
                    target = a['target']
                    rows = outline_rules.configure(target, a['allocations'])
                    p.update(wordTarget=target, allocations=rows, outlineEnforced=True)
                    self.invalidate(p, 1)
                elif kind == 'paper':
                    paper = {k: str(a.get(k, '')) for k in ['id', 'title', 'authors', 'year', 'venue', 'reportId', 'status', 'sourceUrl']}
                    identifier(paper['id'])
                    identifier(paper['reportId'])
                    if paper['sourceUrl'] and not paper['sourceUrl'].startswith(('https://', 'http://')):
                        raise ValueError('论文来源必须是 HTTP(S) 链接。')
                    if not paper['title']:
                        raise ValueError('请填写论文标题。')
                    if a.get('pdfId'):
                        d = self.doc(p, a['pdfId'])
                        if not d or not d['path'].lower().endswith('.pdf'):
                            raise ValueError('PDF 资产不存在。')
                        paper['pdfId'] = d['id']
                        paper['pdfUrl'] = f'/api/asset?project={pid}&id={d["id"]}'
                    p['papers'] = [x for x in p['papers'] if x['id'] != paper['id']]+[paper]
                    self.invalidate(p, 1)
                elif kind == 'reference':
                    source = local_path(a['path']) if Path(a['path']).is_absolute() or re.match(r'^[A-Za-z]:[\\/]', a['path']) else bounded(self.workspace, a['path'])
                    did = 'ref-'+digest(a['path'].encode())[:16]
                    if not self.doc(p, did):
                        self.publish(p, dict(id=did, stage=0, title=source.name, path='preparation/references/'+did+'/'+source.name, source=a['path'], base_revision=None))
                    if not any(r['id'] == did for r in p['references']):
                        p['references'].append(dict(name=source.name, path=self.doc(p, did)['path'], originalPath=str(source), kind=source.suffix.lstrip('.'), id=did))
                        self.invalidate(p, 0)
                elif kind in {'removeReference', 'removePaper'}:
                    field = 'references' if kind == 'removeReference' else 'papers'
                    key = 'path' if field == 'references' else 'id'
                    p[field] = [x for x in p[field] if x[key] != a['id']]
                    self.invalidate(p, 0 if field == 'references' else 1)
                elif kind == 'checkReview':
                    value = str(a['id'])
                    p['reviewChecked'] = [x for x in p['reviewChecked'] if x != value] if value in p['reviewChecked'] else p['reviewChecked']+[value]
                else:
                    raise ValueError('不支持的动作。')
            try:
                self.save()
            except Exception:
                # save 已开始持久化时保留内存中的待写事件，下一次操作先恢复。
                if pid not in self.persisted_in_save and not any(p.get('pendingUserChange') for p in self.state['projects']):
                    self.state = before
                raise
            return copy.deepcopy(result)
