"""网页保存日志与快速未读索引；日志属于课题，快速索引只保存版本与操作标题。"""
import copy
import json
import time
import uuid
from pathlib import Path

TITLES = {'create':'创建课题与篇幅设置','brief':'保存课题说明','publish':'保存文档','reference':'添加参考资料','paper':'保存论文资料','removeReference':'移除参考资料关联','removePaper':'移除论文关联','allocate':'保存大纲目录与字数','plan-units':'保存单元规划','selectProvider':'切换调研方法','relocate':'迁移项目位置','archive':'修改归档状态','delete':'移除项目','checkReview':'保存审阅勾选','importProvider':'导入调研方法'}
PROMPTS = {'create':'请先读取新课题的总字数和大纲目录，按这个体量澄清课题与研究计划。','brief':'请读取最新课题说明，结合总字数和目录重新分析研究边界。','reference':'请阅读新增参考资料，判断对课题、调研和方案的影响。','paper':'请根据最新论文资料继续阅读与综合分析。','removeReference':'请核对被移除的参考资料，重新检查相关论据。','removePaper':'请核对最新文献范围并更新综合分析。','allocate':'请以本次最新修改为依据，调整完整大纲和 unit 计划，使字数规划、完整大纲、单元规划保持一致。','plan-units':'请以最新单元修改为依据，同步字数规划与完整大纲，再核对受影响的稿件。','selectProvider':'请读取当前选中的调研方法，并按该方法继续本课题文献调研。','publish':'请读取用户最新编辑的文档，核对与相关报告及稿件的一致性，再响应本次修改。','relocate':'请以迁移后的项目路径为准读取最新修改。'}


def snapshot(p):
    return copy.deepcopy({k:p.get(k) for k in ['id','name','root','wordTarget','allocations','unitPlanRevision','researchModule','references','papers','archived','deleted','docs','writingUnits']})


def prepare(p, kind, request, before):
    prompt = '请以本次完整大纲的最新编辑为依据，同步字数规划和单元规划，保留用户的研究意图。' if kind == 'publish' and request.get('id') == 'outline' else PROMPTS.get(kind,'请查看用户最新修改，并作出相应处理。')
    prompt = '请先读取本项目的最新用户修改记录，逐页读完并响应。'+prompt
    return dict(id=uuid.uuid4().hex, sequence=p.get('userRevision',0)+1, project=p['id'], time=time.strftime('%Y-%m-%d %H:%M:%S'), action=kind, title=TITLES.get(kind,kind), request=copy.deepcopy(request), before=before, after=snapshot(p), prompt=prompt)


def complete(p):
    """日志成功落盘后才清除待写记录；启动时可重试未完成的日志提交。"""
    item=p.get('pendingUserChange')
    if not item:
        return
    path=Path(p['root'])/'history/user-changes'/f"{item['sequence']:012d}.json"
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if json.loads(path.read_text('utf-8'))['id'] != item['id']:
            raise ValueError('修改记录序号冲突，请保留项目现场。')
    else:
        temporary=path.with_suffix('.tmp')
        with temporary.open('w',encoding='utf-8') as stream:
            stream.write(json.dumps(item,ensure_ascii=False));stream.flush()
            import os
            os.fsync(stream.fileno())
        temporary.replace(path)
    p['userRevision']=item['sequence'];p['lastUserChange']={k:item[k] for k in ['sequence','time','title','prompt']};p.pop('pendingUserChange',None)


def read(p, after=0, limit=25):
    if type(after) is not int or after<0 or after>p.get('userRevision',0):
        raise ValueError('修改记录游标无效。')
    folder=Path(p['root'])/'history/user-changes';rows=[]
    for sequence in range(after+1,min(after+limit,p.get('userRevision',0))+1):
        rows.append(json.loads((folder/f'{sequence:012d}.json').read_text('utf-8')))
    cursor=rows[-1]['sequence'] if rows else after
    return dict(project=p['id'],changes=rows,cursor=cursor,latest=p.get('userRevision',0),more=cursor<p.get('userRevision',0))


def feed(state):
    return [dict(id=p['id'],name=p['name'],root=p['root'],revision=p.get('userRevision',0),read=p.get('changesReadRevision',0),latest=p.get('lastUserChange')) for p in state['projects'] if not p.get('deleted') and p.get('userRevision',0)>p.get('changesReadRevision',0)]
