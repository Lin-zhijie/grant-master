"""用户修改、方法阅读与权威目录的真实存储验收；使用隔离临时目录。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import change_log
import outline_rules
import providers
from store import Store, Conflict

class ChangeDrivenTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.home=patch('store.Path.home',return_value=self.root/'home');self.home.start();self.addCleanup(self.home.stop)
        self.store=Store(self.root,self.root/'data',seed=False)
        self.p=self.store.action(None,'create',dict(id='topic',name='保存验收',target=1200),human=True)

    def read_all(self):
        while True:
            result=self.store.read_updates('topic','changes',agent=True)
            self.store.action('topic','read-changes',dict(receipt=result['receipt']))
            if not result['more']:break
        return result

    def test_history_receipts_paging_and_recovery(self):
        for i in range(29):
            self.store.action('topic','brief',dict(body='保存课题 '+str(i),base_revision=self.store.project('topic').get('topicRevision')),human=True)
        self.assertEqual(self.store.project('topic')['userRevision'],30)
        with self.assertRaises(Conflict):self.store.action('topic','publish',dict(id='report',stage=0,body='# 分析'))
        first=self.store.read_updates('topic','changes',agent=True)
        self.assertEqual(first['cursor'],25);self.assertTrue(first['more'])
        self.store.action('topic','create',dict(id='other',name='其他课题'))
        with self.assertRaises(Conflict):self.store.action('other','read-changes',dict(receipt=first['receipt']))
        with self.assertRaises(Conflict):self.store.read_updates('topic','changes',after=999,agent=True)
        with self.assertRaises(Conflict):self.store.read_updates('topic','changes',after=10,agent=True)
        with self.assertRaises(ValueError):self.store.read_updates('topic','changes',after=999)
        self.store.action('topic','read-changes',dict(receipt=first['receipt']))
        self.assertEqual(self.store.project('topic')['changesReadRevision'],25)
        # 网页历史读取不会消费下一页；服务重启后保留未读范围。
        self.assertEqual(self.store.read_updates('topic','changes',after=25)['cursor'],30)
        self.store=Store(self.root,self.root/'data',seed=False)
        self.assertEqual(self.store.project('topic')['changesReadRevision'],25)
        self.read_all();self.assertEqual(json.loads((self.root/'data/change-feed.json').read_text()),[])
        p=self.store.project('topic')
        # 模拟日志写入失败：课题元数据已保存待写事件，重启恢复，内容不丢失。
        with patch('change_log.complete',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):self.store.action('topic','brief',dict(body='恢复内容',base_revision=p['topicRevision']),human=True)
        # 同进程再次保存也必须先补齐第一条记录，不能覆盖待写日志。
        self.store.action('topic','brief',dict(body='后续内容',base_revision=self.store.project('topic')['topicRevision']),human=True)
        self.store=Store(self.root,self.root/'data',seed=False)
        recovered=self.store.read_updates('topic','changes')['changes']
        self.assertEqual([x['request']['body'] for x in recovered],['恢复内容','后续内容'])
        self.assertEqual(self.store.project('topic')['userRevision'],32)
        external=Path(self.store.project('topic')['root'])/'scheme/external.md';external.write_text('# 外部文件\n\n在保存验证前扫描到。')
        count=self.store.project('topic')['userRevision']
        with self.assertRaises(Conflict):self.store.action('topic','brief',dict(body='错误版本',base_revision='wrong'),human=True)
        self.assertEqual(self.store.project('topic')['userRevision'],count)

    def test_fixed_method_content_gate(self):
        """必须读完整方法；协议变化后旧回执与发布资格都失效。"""
        self.read_all()
        with self.assertRaises(Conflict):
            self.store.action('topic','publish',dict(id='research-plan',stage=1,body='# 调研'))
        source=self.root/'method';source.mkdir()
        (source/'SKILL.md').write_text('# 检索入口')
        protocol=source/'search-protocol.md';protocol.write_text('# 核心协议')
        with patch('providers.bundled',return_value=source):
            method=self.store.read_updates('topic','method',agent=True)
            self.assertIn('# 核心协议',method['body'])
            self.store.action('topic','read-method',dict(receipt=method['receipt']))
            self.store.action('topic','publish',dict(id='research-plan',stage=1,body='# 调研'))
            stale=self.store.read_updates('topic','method',agent=True)
            protocol.write_text('# 更新证据核验规则')
            with self.assertRaises(Conflict):self.store.action('topic','read-method',dict(receipt=stale['receipt']))
            with self.assertRaises(Conflict):self.store.action('topic','paper',dict(id='paper',title='论文',reportId='reading'))
            fresh=self.store.read_updates('topic','method',agent=True)
            self.store.action('topic','read-method',dict(receipt=fresh['receipt']))
            self.store.action('topic','paper',dict(id='paper',title='论文',reportId='reading'))
        for action in ('selectProvider','importProvider'):
            with self.assertRaises(ValueError):self.store.action('topic',action,dict(id='ars',path=str(source),name='拒绝'))

    def test_outline_consistency_underallocation_and_units(self):
        self.store.action('topic','allocate',dict(target=1200,allocations=[dict(title='背景',ratio=40),dict(title='研究内容',ratio=50)]),human=True)
        self.assertEqual(self.store.context('topic')['outlineStatus']['unallocated'],120)
        with self.assertRaises(ValueError):self.store.action('topic','allocate',dict(target=1200,allocations=[dict(title='背景',ratio=101)]),human=True)
        self.assertEqual(self.store.project('topic')['wordTarget'],1200)
        self.store.action('topic','allocate',dict(target=1200,allocations=[dict(title='背景',ratio=40),dict(title='研究内容',ratio=60)]),human=True);self.read_all()
        p=self.store.project('topic');basis=outline_rules.revision(p)
        d=self.store.action('topic','publish',dict(id='outline',stage=3,body='# 大纲\n\n## 研究内容\n\n## 背景',outline_revision=basis))
        self.assertFalse(self.store.context('topic')['outlineStatus']['consistent'])
        self.store.action('topic','publish',dict(id='outline',stage=3,body='# 大纲\n\n## 背景\n\n目标字数：480 字\n\n## 研究内容\n\n目标字数：720 字',outline_revision=basis,base_revision=d['revision']))
        self.assertTrue(self.store.context('topic')['outlineStatus']['consistent'])
        plan=[dict(id='a',section='背景',title='背景',purpose='明确问题',targetWords=480),dict(id='b',section='研究内容',title='内容',purpose='论证方法',targetWords=720)]
        self.store.action('topic','plan-units',dict(units=plan,base_revision=None))
        for unit in self.store.context('topic')['writingUnits']:
            self.store.action('topic','publish',dict(id=unit['id'],stage=4,body='## '+unit['title']+'\n\n有效论证',unit_revision=unit['definitionRevision'],evidence_revisions={}))
        self.store.action('topic','assemble',{})
        self.assertTrue(self.store.context('topic')['assemblyCurrent'])
        self.store.action('topic','allocate',dict(target=1200,allocations=[dict(title='研究内容',ratio=60),dict(title='背景',ratio=40)]),human=True);self.read_all()
        self.assertFalse(self.store.context('topic')['assemblyCurrent'])
        with self.assertRaises(ValueError):self.store.action('topic','assemble',{})
        with self.assertRaises(ValueError):self.store.action('topic','plan-units',dict(units=plan,base_revision=p['unitPlanRevision']))


    def test_latest_unit_and_outline_edits_drive_reconciliation(self):
        self.store.action('topic','allocate',dict(target=1000,allocations=[dict(title='背景',words=500),dict(title='方法',words=500)]),human=True);self.read_all()
        rows=[dict(id='a',section='背景',title='背景',purpose='说明问题',targetWords=500),dict(id='b',section='方法',title='方法',purpose='说明机制',targetWords=500)]
        saved=self.store.action('topic','plan-units',dict(units=rows,base_revision=None))
        rows[0]['targetWords']=300;rows[1]['targetWords']=700
        self.store.action('topic','plan-units',dict(units=rows,base_revision=saved['revision']),human=True)
        self.assertEqual(self.store.project('topic')['allocations'][0]['words'],500)
        self.assertIn('最新单元修改',self.store.read_updates('topic','changes')['changes'][-1]['prompt'])
        self.read_all()
        # AI 按最新单元修改反向协调章节配额，而非强制用户恢复原预算。
        self.store.action('topic','allocate',dict(target=1000,allocations=[dict(title='背景',words=300),dict(title='方法',words=700)]))
        plan=self.store.action('topic','plan-units',dict(units=rows,base_revision=self.store.project('topic')['unitPlanRevision']))
        body='# 完整大纲\n\n## 背景\n目标字数：300 字\n\n## 验证\n目标字数：700 字'
        self.store.action('topic','publish',dict(id='outline',stage=3,body=body),human=True)
        latest=self.store.read_updates('topic','changes')['changes'][-1];self.assertIn('完整大纲的最新编辑',latest['prompt']);self.read_all()
        self.store.action('topic','allocate',dict(target=1000,allocations=[dict(title='背景',words=300),dict(title='验证',words=700)]))
        rows[1]['section']='验证';rows[1]['title']='验证'
        self.store.action('topic','plan-units',dict(units=rows,base_revision=plan['revision']))
        doc=self.store.doc(self.store.project('topic'),'outline')
        self.store.action('topic','publish',dict(id='outline',stage=3,body=body,base_revision=doc['revision'],outline_revision=outline_rules.revision(self.store.project('topic'))))
        self.assertTrue(self.store.context('topic')['outlineStatus']['consistent'])

if __name__=='__main__':unittest.main()
