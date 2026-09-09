"""标题编号的回归：真实发布前拒绝错误，外部编辑和组装不能绕过契约。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import units
import outline_rules
from store import Store


class TitleTest(unittest.TestCase):
    def test_title_contract_and_storage(self):
        with tempfile.TemporaryDirectory() as directory, patch('store.Path.home', return_value=Path(directory)/'home'):
            root=Path(directory);store=Store(root,root/'data',seed=False)
            p=store.create('编号验证',target_words=1000,allocations=[dict(title='研究内容',words=1000)])
            store.action(p['id'],'publish',dict(id='outline',stage=3,body='# 大纲\n\n## 研究内容\n\n目标字数：1000 字',outline_revision=outline_rules.revision(p)))
            rows=[dict(id='chapter',section='研究内容',title='二、研究内容',headingLevel=1,targetWords=0,purpose='章标题'),dict(id='content',section='研究内容',title='2. 研究内容',headingLevel=2,targetWords=1000,purpose='解释机制')]
            bad=[dict(row) for row in rows];bad[1].update(title='二、研究内容',headingLevel=3)
            with self.assertRaisesRegex(ValueError,'重复了父章'):
                store.action(p['id'],'plan-units',dict(units=bad,base_revision=None))
            store.action(p['id'],'plan-units',dict(units=rows,base_revision=None))
            p=store.project(p['id']);u=p['writingUnits'][1]
            args=dict(id='content',stage=4,unit_revision=u['definitionRevision'],evidence_revisions={})
            for body in ['### 二、研究内容\n\n有效内容','### 2. 研究内容\n\n有效内容','## 二、研究内容\n\n有效内容']:
                with self.assertRaisesRegex(ValueError,'单元标题'):
                    store.action(p['id'],'publish',dict(args,body=body))
                self.assertFalse((Path(p['root'])/'writing/units/content.md').exists())
            good='## 2. 研究内容  \r\n\r\n有效内容。\r\n'
            doc=store.action(p['id'],'publish',dict(args,body=good))
            path=Path(p['root'])/'writing/units/content.md'
            with self.assertRaises(ValueError):
                store.action(p['id'],'publish',dict(args,body='## 二、研究内容\n\n错误版本',base_revision=doc['revision']))
            self.assertEqual(path.read_bytes(),good.encode())
            # 外部文件确认也要验标题；扫描和读取不应修改原文件。
            path.write_text('### 二、研究内容\n\n外部错误标题')
            store.scan();p=store.project(p['id']);u=p['writingUnits'][1];d=store.doc(p,'content')
            with self.assertRaises(ValueError):
                store.action(p['id'],'unit-progress',dict(id=u['id'],status='written',unit_revision=u['definitionRevision'],revision=d['revision'],evidence_revisions={}))
            store.action(p['id'],'publish',dict(args,body=good,base_revision=d['revision']))
            store.action(p['id'],'assemble',{})
            self.assertTrue(store.context(p['id'])['assemblyCurrent'])
            manuscript=store.doc(store.project(p['id']),'manuscript')
            wrong=store.path_for(p,manuscript).read_text().replace('## 2. 研究内容','## 二、研究内容')
            store.action(p['id'],'publish',dict(id='manuscript',stage=4,body=wrong,base_revision=manuscript['revision']))
            self.assertFalse(store.context(p['id'])['assemblyCurrent'])
            context=store.context(p['id'])
            with self.assertRaises(ValueError):
                store.action(p['id'],'confirm-assembly',dict(revision=store.doc(p,'manuscript')['revision'],plan_revision=context['unitPlanRevision'],unit_revisions=units.versions(store,p)))

    def test_continuation_and_literal_examples(self):
        unit=dict(title='2. 研究内容',headingLevel=2)
        units.check_body(unit,'正文续写，不重复标题。\n\n### 具体方法\n\n说明。')
        units.check_body(unit,'## 2. 研究内容\n\n```markdown\n# 演示标题\n```\n\n> # 引用标题\n\n正文。')
        units.check_title_tree([(1,'一、背景'),(2,'1. 条件'),(1,'二、方案'),(2,'1. 条件')])
        units.check_body(dict(title='（二）研究内容',headingLevel=2),'## （二）研究内容\n\n用户规定的编号。')


if __name__=='__main__':
    unittest.main()
