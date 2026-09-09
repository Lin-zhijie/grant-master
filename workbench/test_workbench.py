"""真实 HTTP/CLI 集成验收：五阶段、阻塞问答、外部文件变化与交付。

运行 python -m unittest discover -s workbench -v；导出用真实 Pandoc，缺少时
测试失败并说明依赖，避免把未执行导出视为全流程通过。研究内容是测试夹具。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest.mock import patch
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import make_server
from store import Store

REPORT = '# 集成验收报告\n\n## 依据\n\n'+('本段用于验证文件传递、版本一致性和界面展示；不代表真实科研结论。研究判断由 GPT 根据资料生成，并交由用户校对。\n'*3)


class WorkbenchTest(unittest.TestCase):
    def test_shared_research_assets(self):
        """多个课题共用经验、方法和默认模板，只有课题资料落项目。"""
        from export import convert
        local = Store(self.root, self.root / 'shared-data', seed=False)
        first = local.create('first')
        second = local.create('second')
        for project in (first, second):
            context = local.context(project['id'])
            self.assertFalse((Path(project['root']) / 'guidance').exists())
            self.assertFalse((Path(project['root']) / 'literature/methods').exists())
            for file in [context['researchInstructions'], *context['stageGuidance'].values()]:
                self.assertTrue(Path(file).is_file())
                self.assertFalse(Path(file).is_relative_to(Path(project['root'])))
        self.assertEqual(first['researchModule']['entryPath'], second['researchModule']['entryPath'])
        source = Path(first['root']) / 'writing/manuscript.md'
        source.write_text(REPORT, encoding='utf-8')
        content, template = convert(source, first['root'])
        self.assertTrue(content.startswith(b'PK'))
        self.assertFalse((Path(first['root']) / 'preparation/references/Template.docx').exists())
        self.assertEqual(Path(template).name, 'default_reference.docx')

    def test_fixed_method_migration(self):
        """旧选择迁移不触碰稿件、历史或完成状态，归档项目也能读取方法。"""
        import providers
        local = Store(self.root, self.root / 'method-data', seed=False)
        p = local.create('原有课题')
        p.update(researchModule=dict(id='custom-example', revision='old', root='/original/method'),
                 methodReadRevision='old-receipt', completed=[True] * 5, archived=True,
                 userRevision=7, changesReadRevision=5)
        original = p['root']
        topic = Path(original) / 'preparation/topic.md'
        topic.write_text('# 保留用户课题', encoding='utf-8')
        with local.lock:
            local.save()
        recovered = Store(self.root, local.data, seed=False)
        project = recovered.project(p['id'])
        self.assertEqual(project['root'], original)
        self.assertEqual(topic.read_text('utf-8'), '# 保留用户课题')
        self.assertEqual(project['completed'], [True] * 5)
        self.assertEqual((project['userRevision'], project['changesReadRevision']), (7, 5))
        self.assertEqual(project['researchModule']['id'], 'academic-search')
        self.assertEqual(project['researchMethodHistory'][0]['id'], 'custom-example')
        self.assertNotIn('methodReadRevision', project)
        self.assertEqual(recovered.read_updates(p['id'], 'method')['body'], providers.instructions())
        again = Store(self.root, local.data, seed=False)
        self.assertEqual(len(again.project(p['id'])['researchMethodHistory']), 1)
        self.assertFalse((Path(original) / 'literature/methods').exists())
        self.assertNotIn('researchModules', recovered.snapshot())

    def test_portable_demo_bundle(self):
        """没有运行状态的新克隆与异地工作区均读取同一批真实文件，重启保留编辑。"""
        clone = self.root / 'clone'
        bundle = clone / '.grant-master'
        original = Path(__file__).resolve().parents[1] / '.grant-master'
        bundle.mkdir(parents=True)
        shutil.copyfile(original / 'demo.json', bundle / 'demo.json')
        shutil.copytree(original / 'projects/demo', bundle / 'projects/demo')
        shutil.copytree(original.parent / 'references/stages', clone / 'references/stages')
        # 修改真实 Markdown，验证初始化不是读取另一份正文快照。
        manuscript = bundle / 'projects/demo/writing/manuscript.md'
        manuscript.write_text(REPORT, encoding='utf-8')
        with patch('store.__file__', str(clone / 'workbench/store.py')):
            local = Store(clone, bundle)
            self.assertEqual(local.context('demo')['root'], str(bundle / 'projects/demo'))
            self.assertEqual(manuscript.read_text('utf-8'), REPORT)
            remote = self.root / 'separate-workspace'
            installed = Store(remote, remote / '.grant-master')
            target = remote / '.grant-master/projects/demo/writing/manuscript.md'
            self.assertEqual(target.read_text('utf-8'), REPORT)
            target.write_text(REPORT + '\n用户编辑', encoding='utf-8')
            Store(remote, remote / '.grant-master')
            self.assertTrue(target.read_text('utf-8').endswith('用户编辑'))
            self.assertEqual(len(installed.context('demo')['docs']), len(local.context('demo')['docs']))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home_patch = patch('store.Path.home', return_value=self.root / 'home')
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)
        self.start()
        self.call('create', {'name': '集成验收课题', 'id': 'test'})

    def start(self):
        self.server = make_server(self.root, self.root/'.grant-master', 0, seed=False)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = 'http://127.0.0.1:'+str(self.server.server_port)
        self.connection = self.root/'connection.json'
        self.connection.write_text(json.dumps(dict(url=self.url, token=self.server.token)), encoding='utf-8')

    def stop(self):
        self.server.stop_event.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def tearDown(self):
        self.stop()
        self.tmp.cleanup()

    def get(self, path='/api/state'):
        with urlopen(self.url+path, timeout=5) as response:
            return json.load(response)

    def call(self, action, value=None, pid='test', human=False):
        headers = {'Content-Type': 'application/json'}
        if human:
            headers['Origin'] = self.url
        else:
            headers['Authorization'] = 'Bearer '+self.server.token
        request = Request(self.url+'/api/action', data=json.dumps(dict(project=pid, action=action, value=value or {})).encode(), headers=headers)
        with urlopen(request, timeout=30) as response:
            return json.load(response)['result']

    def context(self, pid='test'):
        return self.get('/api/context?project='+pid)

    def publish(self, did, stage, body=REPORT, base=None):
        self.read_pending()
        if stage == 1:
            subprocess.run(self.cli('method','--project','test'),capture_output=True,check=True)
        if did == 'outline' and body == REPORT:
            body = '# 完整大纲\n\n' + '\n\n'.join('## '+a['title']+'\n\n目标字数：'+str(a['words'])+' 字\n\n'+REPORT.split('## 依据\n\n')[-1] for a in self.context()['allocations'])
        unit = next((u for u in self.context()['writingUnits'] if u['id'] == did), {})
        # 单元夹具使用计划标题，报告正文作为普通段落保留。
        if unit and body.startswith('# 集成验收报告'):
            body = '#' * unit['headingLevel'] + ' ' + unit['title'] + '\n\n' + body.replace('# 集成验收报告', '集成验收报告', 1).replace('## 依据', '依据', 1).replace('## 验证', '验证', 1)
        return self.call('publish', dict(id=did, stage=stage, title=did, body=body, base_revision=base, unit_revision=unit.get('definitionRevision'), evidence_revisions=unit.get('evidenceRevisions'), outline_revision=self.context()['outlineStatus']['revision']))

    def read_pending(self):
        while self.context().get('userRevision',0)>self.context().get('changesReadRevision',0):
            subprocess.run(self.cli('changes','--project','test'),capture_output=True,check=True)

    def cli(self, *args):
        return [sys.executable, str(Path(__file__).parent/'gm.py'), '--connection', str(self.connection), *args]

    def test_full_pipeline_and_docx(self):
        self.call('brief', dict(body='研究可交互研究工作台的可靠文件传递与人工决策机制。', base_revision=None), human=True)
        self.publish('preparation', 0)
        self.call('finish', {'stage': 0})
        self.publish('research-plan', 1)
        # 使用实际 PDF 文件格式，页面按原样提供；研究报告是明确的测试夹具。
        pdf = self.root/'paper.pdf'
        pdf.write_bytes(b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF')
        self.call('publish', dict(id='pdf1', stage=1, path='literature/paper.pdf', source='paper.pdf'))
        self.publish('reading1', 1)
        self.call('paper', dict(id='paper1', title='测试论文', reportId='reading1', pdfId='pdf1'))
        self.publish('perspective', 1)
        self.call('finish', {'stage': 1})
        self.publish('scheme', 2)
        self.call('finish', {'stage': 2})
        self.call('allocate', dict(target=1000, allocations=[dict(title='研究内容', words=1000)]), human=True)
        self.publish('outline', 3)
        self.call('finish', {'stage': 1})
        self.call('finish', {'stage': 2})
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 3})
        self.call('plan-units', dict(base_revision=None, units=[dict(id=did,section='研究内容',title=did,targetWords=500,purpose='验证单元论证任务',evidence=['scheme']) for did in ['unit-a','unit-b']]))
        self.call('finish', {'stage': 3})
        self.publish('unit-a', 4)
        self.publish('unit-b', 4, REPORT.replace('依据', '验证'))
        manuscript = self.call('assemble', dict(units=['unit-a', 'unit-b']))
        self.publish('assembly', 4)
        self.publish('review', 4)
        self.call('review', dict(revision=manuscript['revision'], passed=True))
        export = self.call('export')
        with zipfile.ZipFile(export['path']) as docx:
            self.assertIn('word/document.xml', docx.namelist())
            self.assertIn('集成验收报告', docx.read('word/document.xml').decode())
        self.call('finish', {'stage': 4})
        self.assertEqual(self.context()['completed'], [True]*5)
        # 导出文件被替换时，正文相同也不能继续使用上次导出的证明。
        Path(export['path']).write_bytes(b'not a docx')
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 4})
        self.call('export')
        Path(export['path']).unlink()
        self.call('export')
        self.call('finish', {'stage': 4})
        self.assertFalse((Path(self.context()['root'])/'workflow/proposal_state.yaml').exists())
        persisted = json.loads((Path(self.context()['root']) / '.grant-master-project.json').read_text('utf-8'))
        self.assertTrue(all('body' not in d for d in persisted['project']['docs']))
        # 全文修订后，已审阅和交付状态随之过期。
        self.publish('manuscript', 4, REPORT+'\n人工补充。', manuscript['revision'])
        self.assertFalse(self.context()['completed'][4])
        with self.assertRaises(HTTPError):
            self.call('export')

    def test_unit_plan_versions_revision_and_merge(self):
        """计划、稿件、证据和全文合并的版本链不能由旧稿或外部编辑绕过。"""
        self.call('allocate', dict(target=1000, allocations=[dict(title='研究内容', words=1000)]), human=True)
        self.publish('outline', 3)
        evidence = self.publish('evidence', 2)
        plan = [dict(id=did,section='研究内容',title=did,targetWords=words,purpose='论证核心机制',evidence=['evidence']) for did,words in [('heading',0),('part-a',500),('part-b',500)]]
        saved = self.call('plan-units', dict(base_revision=None,units=plan))
        with self.assertRaises(HTTPError):
            self.call('plan-units', dict(base_revision=None,units=plan))
        with self.assertRaises(HTTPError):
            self.call('assemble')
        a = self.publish('part-a', 4)
        b = self.publish('part-b', 4)
        with self.assertRaises(HTTPError):
            self.call('assemble',dict(units=['part-b','part-a','heading']))
        manuscript = self.call('assemble')
        self.assertTrue(self.context()['assemblyCurrent'])
        self.call('revise-units',dict(units=['part-a'],reason='补充机制解释'))
        self.assertEqual(next(u for u in self.context()['writingUnits'] if u['id']=='part-a')['status'],'needs_revision')
        manual = self.publish('manuscript',4,REPORT+'人工全文修改。',manuscript['revision'])
        a = self.publish('part-a',4,REPORT+'单元更新。',a['revision'])
        with self.assertRaises(HTTPError):
            self.call('assemble')
        with self.assertRaises(HTTPError):
            self.call('review',dict(revision=manual['revision'],passed=True))
        ctx = self.context()
        merged = self.publish('manuscript',4,REPORT+'单元更新。人工全文修改。',manual['revision'])
        self.call('confirm-assembly',dict(revision=merged['revision'],plan_revision=ctx['unitPlanRevision'],unit_revisions={u['id']:u['contentRevision'] for u in ctx['writingUnits']}))
        self.assertTrue(self.context()['assemblyCurrent'])
        old_definition = next(u for u in ctx['writingUnits'] if u['id']=='part-a')['definitionRevision']
        plan[1]['targetWords'],plan[2]['targetWords']=600,400
        self.call('plan-units',dict(base_revision=saved['revision'],units=plan))
        with self.assertRaises(HTTPError):
            self.call('publish',dict(id='part-a',stage=4,body=REPORT,base_revision=a['revision'],unit_revision=old_definition))
        # 扫描到外部改动只能识别新内容，不能认定它符合新计划。
        path=Path(self.context()['root'])/'writing/units/part-a.md'
        path.write_text('外部写入：'+REPORT.split('## 依据\n\n')[-1],encoding='utf-8')
        ctx=self.context();unit=next(u for u in ctx['writingUnits'] if u['id']=='part-a')
        self.assertEqual(unit['status'],'needs_revision')
        self.call('unit-progress',dict(id=unit['id'],status='written',revision=unit['contentRevision'],unit_revision=unit['definitionRevision'],evidence_revisions=unit['evidenceRevisions']))
        unit=next(u for u in self.context()['writingUnits'] if u['id']=='part-a')
        self.assertEqual(unit['status'],'written')
        self.publish('evidence',2,REPORT+'证据变化',evidence['revision'])
        self.assertEqual(next(u for u in self.context()['writingUnits'] if u['id']=='part-a')['status'],'needs_revision')
        with self.assertRaises(HTTPError):
            self.call('publish',dict(id=unit['id'],stage=4,body=REPORT,base_revision=unit['contentRevision'],unit_revision=unit['definitionRevision'],evidence_revisions=unit['evidenceRevisions']))
        # 重启读取同一计划和返修状态，而非从头初始化。
        restored=Store(self.root,self.server.store.data,seed=False)
        self.assertEqual(restored.context('test')['unitPlanRevision'],self.context()['unitPlanRevision'])

    def test_blocking_cli_answer_and_restart(self):
        args = self.root/'question.json'
        args.write_text(json.dumps(dict(id='q1', title='采用哪个研究范围？', options=['小规模验证', '全面验证'])), encoding='utf-8')
        process = subprocess.Popen(self.cli('ask', '--project', 'test', '--json', str(args), '--wait'), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic()+5
            while not self.context()['questions'] and time.monotonic() < deadline:
                time.sleep(.05)
            self.assertIsNone(process.poll(), '尚无回答时 CLI 必须阻塞')
            self.stop()
            self.start()
            self.assertEqual(self.context()['questions'][0]['status'], 'pending')
            self.call('answer', dict(id='q1', answer=dict(choice='小规模验证', text='先完成一个闭环')), human=True)
            output, errors = process.communicate(timeout=8)
            self.assertEqual(process.returncode, 0, errors.decode())
            self.assertEqual(json.loads(output)['answer']['choice'], '小规模验证')
        finally:
            if process.poll() is None:
                process.kill(); process.communicate()

    def test_question_expiry_timeout_permissions_and_cancel(self):
        d = self.publish('preparation', 0)
        self.call('ask', dict(id='q2', title='确认范围', options=['确认'], dependencies={'preparation': d['revision']}))
        result = subprocess.run(self.cli('wait', '--id', 'q2', '--timeout', '.2'), capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)['status'], 'pending')
        with self.assertRaises(HTTPError) as error:
            self.call('answer', dict(id='q2', answer=dict(choice='确认', text='')))
        self.assertEqual(error.exception.code, 403)
        self.publish('preparation', 0, REPORT+'更新', d['revision'])
        with self.assertRaises(HTTPError):
            self.call('answer', dict(id='q2', answer=dict(choice='确认', text='')), human=True)
        self.call('ask', dict(id='q3', title='取消验证'))
        self.call('cancel', human=True)
        self.assertEqual(self.get('/api/question?id=q3')['status'], 'cancelled')

    def test_files_conflicts_isolation_and_archive(self):
        d = self.publish('preparation', 0)
        root = Path(self.context()['root'])
        file = root/d['path']
        file.write_text(REPORT+'外部修改', encoding='utf-8')
        with self.assertRaises(HTTPError) as error:
            self.publish('preparation', 0, REPORT+'过时编辑', d['revision'])
        self.assertEqual(error.exception.code, 409)
        self.assertIn('外部修改', file.read_text('utf-8'))
        (root/'scheme/new-analysis.md').write_text(REPORT, encoding='utf-8')
        self.assertIn('new-analysis', [x['id'] for x in self.context()['docs']])
        file.unlink()
        self.assertTrue(next(x for x in self.get()['projects'][0]['docs'] if x['id']=='preparation')['missing'])
        self.call('create', dict(id='other', name='另一个独立项目'))
        self.assertFalse(self.context('other')['docs'])
        with self.assertRaises(HTTPError):
            self.call('publish', dict(id='escape', stage=0, path='../outside.md', body=REPORT))
        self.call('archive', human=True)
        with self.assertRaises(HTTPError):
            self.publish('anything', 0)
        self.call('archive', human=True)
        self.call('delete', human=True)
        self.assertTrue(root.exists())
        self.assertEqual(len(self.get()['projects']), 1)

    def test_assembly_preserves_fulltext_edits_and_gates(self):
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 0})
        self.publish('unit-a', 4)
        d = self.call('assemble', dict(units=['unit-a']))
        manual = REPORT+'\n人工保留的内容。'
        self.publish('manuscript', 4, manual, d['revision'])
        with self.assertRaises(HTTPError):
            self.call('assemble', dict(units=['unit-a']))
        root = Path(self.context()['root'])
        self.assertEqual((root/'writing/manuscript.md').read_text('utf-8'), manual)
        self.assertTrue((root/'candidates/manuscript.md').is_file())
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 0}, human=True)
        with self.assertRaises(HTTPError):
            self.call('allocate', dict(target=1000, allocations=[dict(title='内容', words=1100)]))

    def test_sse_version_event(self):
        stream = urlopen(self.url+'/api/events', timeout=5)
        try:
            self.assertTrue(stream.readline().startswith(b'id: '))
            stream.readline(); stream.readline()
            self.publish('preparation', 0)
            self.assertTrue(stream.readline().startswith(b'id: '))
        finally:
            stream.close()

    def test_empty_reading_reference_readd_and_root_binding(self):
        self.call('brief', dict(body='验证参考资料和论文阅读的有效内容，以及独立执行目录。', base_revision=None))
        self.publish('preparation', 0)
        self.call('finish', {'stage': 0})
        self.publish('research-plan', 1)
        self.publish('perspective', 1)
        d = self.publish('reading', 1, '')
        self.call('paper', dict(id='paper', title='空报告验收', reportId='reading'))
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 1})
        self.publish('reading', 1, REPORT, d['revision'])
        self.call('finish', {'stage': 1})
        for folder in ['one', 'two']:
            (self.root/folder).mkdir()
            (self.root/folder/'same.md').write_text(REPORT+folder, encoding='utf-8')
            self.call('reference', dict(path=folder+'/same.md'), human=True)
        self.assertEqual(len(self.context()['references']), 2)
        self.call('removeReference', dict(id='one/same.md'), human=True)
        self.call('reference', dict(path='one/same.md'), human=True)
        self.assertEqual(len(self.context()['references']), 2)
        # 已有目录或 worktree 绑定到原路径；原有文件不会被覆盖。
        repository = self.root/'git-source'
        subprocess.run(['git', 'init', '--quiet', str(repository)], check=True)
        subprocess.run(['git', '-C', str(repository), '-c', 'user.name=Workbench Test', '-c', 'user.email=test@localhost.invalid',
                        'commit', '--quiet', '--allow-empty', '-m', 'test: 初始化工作台验收仓库', '-m', '用于验证现成 worktree 绑定，不修改用户仓库。'], check=True)
        root = self.root/'existing'
        subprocess.run(['git', '-C', str(repository), 'worktree', 'add', '--quiet', '--detach', str(root)], check=True)
        (root/'original.md').write_text('保留原件', encoding='utf-8')
        self.call('create', dict(id='bound', name='已有目录项目', root=str(root)))
        self.assertEqual(Path(self.context('bound')['root']), root)
        self.assertEqual((root/'original.md').read_text('utf-8'), '保留原件')
        nested = root/'child'
        nested.mkdir()
        with self.assertRaises(HTTPError):
            self.call('create', dict(name='重叠目录', root=str(nested)))

    def test_origin_placeholder_and_cancel_guards(self):
        req = Request(self.url+'/api/action', data=b'{}', headers={'Content-Type':'application/json', 'Origin':'https://untrusted.invalid'})
        with self.assertRaises(HTTPError) as error:
            urlopen(req)
        self.assertEqual(error.exception.code, 403)
        self.call('brief', dict(body='检查占位内容与取消后操作不能绕过后端约束。', base_revision=None))
        topic = self.context()['topicRevision']
        self.call('ask', dict(id='topic-q', title='确认目标', dependencies={'topic':topic}))
        self.call('brief', dict(body='新的目标已经发生变更，需要重新确认研究范围。', base_revision=topic))
        self.assertEqual(self.get('/api/question?id=topic-q')['status'], 'superseded')
        self.publish('preparation', 0, REPORT+'待填写')
        with self.assertRaises(HTTPError):
            self.call('finish', {'stage': 0})
        self.call('cancel', human=True)
        with self.assertRaises(HTTPError):
            self.publish('cancelled-write', 0)
        self.call('progress', {'step':'用户已明确恢复'})
        self.publish('resumed-write', 0)

    def test_project_locations(self):
        """真实目录迁移覆盖元数据、内容、继续编辑、重启及失败保护。"""
        with tempfile.TemporaryDirectory() as outside:
            parent = Path(outside)
            created = self.call('create', dict(name='外部目录项目', id='external', parent=outside), human=True)
            self.assertEqual(Path(created['root']), parent/'external')
            folders = self.call('folders', {'path': outside}, human=True)
            self.assertIn('external', [e['name'] for e in folders['entries']])
            # 打开只接收项目标识，不能注入任意 shell 命令或其他路径。
            with patch('server.open_folder') as opened:
                self.call('openFolder', human=True)
                opened.assert_called_once_with(Path(self.context()['root']))
            with self.assertRaises(HTTPError):
                self.call('create', dict(name='重复位置', root=created['root']), human=True)
            self.call('brief', dict(body='验证项目目录迁移后研究目标与分析内容完整保留。', base_revision=None))
            doc = self.publish('preparation', 0)
            self.call('finish', {'stage': 0})
            before = self.context()
            original = Path(before['root'])
            (original/'history').mkdir()
            (original/'history/历史.txt').write_text('历史版本', encoding='utf-8')
            # 保存失败时磁盘原件、内存 root 与 revision 都不能被切换。
            failure = parent/'failure'
            failure.mkdir()
            revision = self.server.store.state['revision']
            with patch('store.atomic', side_effect=OSError('模拟磁盘写入失败')):
                with self.assertRaises(HTTPError):
                    self.call('relocate', dict(parent=str(failure), base_root=str(original)), human=True)
            self.assertEqual(self.context()['root'], str(original))
            self.assertEqual(self.server.store.state['revision'], revision)
            self.assertNotIn('retainedRoots', self.context())
            result = self.call('relocate', dict(parent=outside, base_root=str(original)), human=True)
            moved = Path(result['root'])
            self.assertEqual(moved, parent/'test')
            self.assertTrue(original.is_dir())
            self.assertEqual((moved/'history/历史.txt').read_text('utf-8'), '历史版本')
            after = self.context()
            for key in ['id', 'docs', 'completed', 'topicRevision', 'currentStage']:
                self.assertEqual(after[key], before[key])
            self.assertEqual(after['retainedRoots'], [str(original)])
            self.assertIn('集成验收报告', self.get()['projects'][0]['docs'][0]['body'])
            # 旧位置被记为备份，不允许另一个项目占用。
            with self.assertRaises(HTTPError):
                self.call('create', dict(name='占用备份', root=str(original)))
            with self.assertRaises(HTTPError):
                self.call('relocate', dict(parent=str(self.root), base_root=str(original)), human=True)
            with self.assertRaises(HTTPError):
                self.call('relocate', dict(parent=outside, base_root=str(moved)), human=True)
            self.publish('preparation', 0, REPORT+'迁移后编辑', doc['revision'])
            self.assertEqual((original/'preparation/preparation.md').read_text('utf-8'), REPORT)
            (moved/'preparation/external.md').write_text('# 外部变更\n\n实时显示', encoding='utf-8')
            self.assertIn('external', [d['id'] for d in self.context()['docs']])
            self.call('progress', {'step':'测试研究运行'})
            with self.assertRaises(HTTPError):
                self.call('relocate', dict(parent=str(self.root), base_root=str(moved)), human=True)
            self.call('cancel', human=True)
            self.stop()
            self.start()
            self.assertEqual(self.context()['root'], str(moved))
            self.assertIn('迁移后编辑', (moved/'preparation/preparation.md').read_text('utf-8'))

    def test_event_stop_resume_and_consumption(self):
        """真实等待进程中断后回答仍可提交，恢复读取不消费，确认后才可推进。"""
        self.call('brief', dict(body='研究中断期间用户响应的持久保存与恢复处理。', base_revision=None))
        d = self.publish('preparation', 0)
        question = dict(id='durable', title='请选择实验边界', explanation='确认资源与验证范围。', context='请结合首轮报告作出判断。',
                        selection='multiple', options=[dict(id='option-'+str(i), label='方案 '+str(i), description='第 '+str(i)+' 个候选') for i in range(30)],
                        dependencies={'preparation':d['revision']})
        q = self.call('ask', question)
        process = subprocess.Popen(self.cli('wait', '--id', q['id']), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            time.sleep(.2)
            self.assertIsNone(process.poll())
            process.terminate(); process.communicate(timeout=5)
            self.call('pause', human=True)
            paused = subprocess.run(self.cli('wait', '--id', q['id']), capture_output=True, timeout=5)
            self.assertEqual(paused.returncode, 5)
            self.assertEqual(self.context()['questions'][0]['status'], 'pending')
            answer = dict(choices=['option-1', 'option-29'], text='请保留其他可能性。', disposition='submit', event_revision=q['eventRevision'])
            with patch('store.atomic', side_effect=OSError('模拟响应保存失败')):
                with self.assertRaises(HTTPError):
                    self.call('answer', dict(id=q['id'], answer=answer), human=True)
            self.assertEqual(self.context()['questions'][0]['status'], 'pending')
            responded = self.call('answer', dict(id=q['id'], answer=answer), human=True)
            self.call('answer', dict(id=q['id'], answer=answer), human=True)
            self.stop(); self.start()
            self.assertEqual(self.context()['responses'][0]['answer'], answer)
            self.assertEqual(self.context()['responses'][0]['consumed'], False)
            again = subprocess.run(self.cli('wait', '--id', q['id']), capture_output=True, timeout=5)
            self.assertEqual(json.loads(again.stdout)['answer'], answer)
            self.call('progress', {'step':'用户已恢复，处理已保存回答'})
            with self.assertRaises(HTTPError):
                self.call('finish', {'stage':0})
            ack = dict(id=q['id'], answer_revision=responded['answerRevision'], summary='采用所选边界，保留其他候选，下一步开展文献调研。')
            with self.assertRaises(HTTPError):
                self.call('ack', ack, human=True)
            self.call('create', dict(id='other-event', name='其他项目'))
            with self.assertRaises(HTTPError):
                self.call('ack', ack, pid='other-event')
            with patch('store.atomic', side_effect=OSError('模拟确认保存失败')):
                with self.assertRaises(HTTPError):
                    self.call('ack', ack)
            self.assertFalse(self.context()['responses'][0]['consumed'])
            self.call('ack', ack)
            self.call('ack', ack)
            self.assertEqual(self.context()['responses'], [])
            self.call('finish', {'stage':0})
            rejected = self.call('ask', dict(id='reject-test', title='是否允许这一备选方向？', options=['可以']))
            rejection = self.call('answer', dict(id=rejected['id'], answer=dict(choices=[], text='不符合研究边界。', disposition='reject')), human=True)
            result = subprocess.run(self.cli('wait', '--id', rejected['id']), capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)['status'], 'rejected')
            self.assertFalse(rejection['consumed'])
        finally:
            if process.poll() is None:
                process.kill(); process.communicate()

    def test_form_events_and_workspace_start(self):
        """保存表单不回答事件；选择项目及最终保存版本可恢复且受后端校验。"""
        q = self.call('ask', dict(id='choose-project', kind='form', form='project', title='选择或新建研究项目'), pid=None)
        self.assertEqual(self.get('/api/context')['questions'][0]['id'], q['id'])
        selected = self.call('answer', dict(id=q['id'], answer=dict(choices=[], text='', disposition='submit', project='test', form_revision=q['formRevision'])), pid=None, human=True)
        self.assertEqual(self.get('/api/context')['responses'][0]['answer']['project'], 'test')
        self.call('ack', dict(id=q['id'], answer_revision=selected['answerRevision'], summary='绑定所选项目，下一步收集课题说明。'), pid=None)
        q = self.call('ask', dict(id='fill-brief', kind='form', form='brief', title='填写课题与参考资料', dependencies={'topic':None}))
        with self.assertRaises(HTTPError):
            self.call('answer', dict(id=q['id'], answer=dict(text='', choices=[], form_revision=q['formRevision'])), human=True)
        self.call('brief', dict(body='请研究在网页与 AI 执行中断之间可靠保存意见的机制。', base_revision=None), human=True)
        current = self.context()['questions'][0]
        self.assertEqual(current['status'], 'pending')
        with self.assertRaises(HTTPError):
            self.call('answer', dict(id=q['id'], answer=dict(text='', choices=[], form_revision=q['formRevision'])), human=True)
        response = self.call('answer', dict(id=q['id'], answer=dict(text='', choices=[], form_revision=current['formRevision'])), human=True)
        self.assertEqual(response['status'], 'answered')
        self.call('brief', dict(body='表单确认后再次修改研究目标，恢复时必须核对新目标。', base_revision=self.context()['topicRevision']), human=True)
        self.assertTrue(next(r for r in self.context()['responses'] if r['id']==q['id'])['basisChanged'])
        # 决策在回答之后发生依据变化，保留原意见并提示 AI 核对。
        d = self.publish('scheme', 2)
        q = self.call('ask', dict(id='basis-change', title='确认此方案？', dependencies={'scheme':d['revision']}))
        self.call('answer', dict(id=q['id'], answer=dict(text='同意这一版本', choices=[])), human=True)
        self.publish('scheme', 2, REPORT+'修改依据', d['revision'])
        changed = next(q for q in self.context()['responses'] if q['id']=='basis-change')
        self.assertTrue(changed['basisChanged'])
        self.assertEqual(changed['answer']['text'], '同意这一版本')
        # 表单只豁免目标文件，其他冻结依据变化仍使它失效。
        d = self.context()['docs'][0]
        q = self.call('ask', dict(id='edit-doc', kind='form', form='document', document='outline', title='修改大纲', dependencies={d['id']:d['revision']}))
        self.publish(d['id'], d['stage'], REPORT+'新依据', d['revision'])
        self.assertEqual(self.get('/api/question?id='+q['id'])['status'], 'superseded')
        # 删除保留历史的项目不会导致全局快照读取异常。
        self.call('cancel', human=True)
        self.call('delete', human=True)
        self.assertEqual(self.get()['projects'], [])

    def test_worktree_location(self):
        """Git 本身更新 linked worktree 登记，迁移后仍可读取 Git 状态。"""
        repo, source, parent = self.root/'repo', self.root/'linked', self.root/'destination'
        parent.mkdir()
        subprocess.run(['git', 'init', '--quiet', str(repo)], check=True)
        subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@localhost.invalid',
                        'commit', '--quiet', '--allow-empty', '-m', 'test: 初始化位置验收'], check=True)
        subprocess.run(['git', '-C', str(repo), 'worktree', 'add', '--quiet', '--detach', str(source)], check=True)
        self.call('create', dict(id='linked', name='工作树迁移', root=str(source)))
        result = self.call('relocate', dict(parent=str(parent), base_root=str(source)), pid='linked', human=True)
        target = parent/'linked'
        self.assertEqual(result['root'], str(target))
        self.assertFalse(source.exists())
        self.assertIsNone(result['retainedRoot'])
        subprocess.run(['git', '-C', str(target), 'status', '--porcelain'], capture_output=True, check=True)
        listing = subprocess.check_output(['git', '-C', str(repo), 'worktree', 'list', '--porcelain'], text=True)
        self.assertIn(str(target).replace('\\', '/'), listing.replace('\\', '/'))
        # 保存失败时同时回退 Git 登记和项目元数据。
        with patch('store.atomic', side_effect=OSError('模拟状态写入失败')):
            with self.assertRaises(HTTPError):
                self.call('relocate', dict(parent=str(self.root), base_root=str(target)), pid='linked', human=True)
        self.assertEqual(self.context('linked')['root'], str(target))
        subprocess.run(['git', '-C', str(target), 'status', '--porcelain'], capture_output=True, check=True)


if __name__ == '__main__':
    unittest.main()
