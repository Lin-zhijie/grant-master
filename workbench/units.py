"""写作单元规则：计划由后端维护，稿件是否完成以内容和所依据的计划版本为准。"""
import outline_rules
import copy
import hashlib
import json
import re


def revision(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def word_count(text):
    """中文按汉字、英文和数字按词统计；预算不作为实际字数的硬性截断。"""
    text = re.sub(r'^#{1,6}\s+.*$', '', text, flags=re.M)
    return len(re.findall(r'[\u3400-\u9fff]|[A-Za-z0-9]+(?:[-\'][A-Za-z0-9]+)*', text))


def headings(body):
    """只读正文 ATX 标题，跳过代码围栏；引用块不属于文档标题。"""
    result, fence = [], ''
    for line in body.splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})', line)
        if marker:
            value = marker[1]
            if not fence:
                fence = value
            elif value[0] == fence[0] and len(value) >= len(fence) and not line[marker.end():].strip():
                fence = ''
            continue
        match = re.match(r'^ {0,3}(#{1,6})\s+(.+?)\s*$', line)
        if match and not fence:
            result.append((len(match[1]), re.sub(r'\s+#+$', '', match[2]).strip()))
    return result


def numbered(title):
    return bool(re.match(r'^(?:[一二三四五六七八九十百]+[、．.]|\d+(?:\.\d+)*[.．、]?\s)', title))


def check_title_tree(rows):
    """已编号的父章不能再作为自己的子标题；不同分支可重复合法标题。"""
    ancestors = []
    for level, title in rows:
        while ancestors and ancestors[-1][0] >= level:
            ancestors.pop()
        if numbered(title) and any(parent == title for _, parent in ancestors):
            raise ValueError('子标题重复了父章“'+title+'”，请核对大纲编号与层级。')
        ancestors.append((level, title))


def check_body(unit, body):
    """标题逐字遵循单元计划；无所属标题的续写段落不重复生成标题。"""
    rows = headings(body)
    expected = (unit['headingLevel'], unit['title'].strip())
    starts_heading = re.match(r'^ {0,3}#{1,6}\s+', body.lstrip('\r\n'))
    owned = [row for row in rows if row[0] <= unit['headingLevel']]
    if starts_heading and rows and rows[0] != expected or owned and owned != [expected]:
        raise ValueError('单元标题必须保持“'+'#'*expected[0]+' '+expected[1]+'”，请按最新计划修正编号与层级。')
    check_title_tree([expected] + [row for row in rows if row[0] > unit['headingLevel']])


def check_manuscript(p, body):
    """整稿确认时核对有编号的计划标题，防止人工合并改变编号后沿用完成状态。"""
    rows = headings(body)
    check_title_tree(rows)
    cursor, seen = 0, set()
    for unit in p.get('writingUnits', []):
        expected = (unit.get('headingLevel'), unit['title'].strip())
        if not numbered(expected[1]) or expected in seen:
            continue
        seen.add(expected)
        try:
            cursor = rows.index(expected, cursor)+1
        except ValueError:
            raise ValueError('全文缺少计划标题“'+expected[1]+'”或层级/顺序已改变，请同步大纲与稿件。') from None


def plan(store, p, rows, enforce_budget=True):
    """验证全部计划后一次替换；删除计划项不会删除对应稿件。"""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 300:
        raise ValueError('请提供 1–300 个写作单元。')
    sections = {a['title']: a['words'] for a in p['allocations']}
    totals = dict.fromkeys(sections, 0)
    old = {u['id']: u for u in p.get('writingUnits', [])}
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('单元必须是对象。')
        unit = {k: row.get(k, '') for k in ['id', 'section', 'title', 'purpose', 'constraints']}
        if any(not isinstance(v, str) or len(v) > 10000 for v in unit.values()):
            raise ValueError('单元文本字段无效。')
        if not re.fullmatch(r'[\w:-]{1,120}', unit['id']) or unit['id'] in {'manuscript', 'review', 'assembly', 'output'} or any(u['id'] == unit['id'] for u in result):
            raise ValueError('单元 ID 重复、无效或与全文资产冲突。')
        if not all(unit[k].strip() for k in ['title', 'section', 'purpose']):
            raise ValueError('每个单元必须说明章节、标题和论证任务。')
        top = unit['section'].split(' / ')[0]
        if top not in totals:
            raise ValueError('单元章节必须对应字数规划，子节用“ / ”分隔。')
        words = row.get('targetWords')
        if type(words) is not int or not 0 <= words <= 100000:
            raise ValueError('单元目标字数必须是非负整数。')
        unit.update(targetWords=words, headingLevel=row.get('headingLevel', 2))
        if type(unit['headingLevel']) is not int or not 1 <= unit['headingLevel'] <= 6:
            raise ValueError('标题层级必须为 1–6。')
        for key in ['evidence', 'paragraphSlots']:
            values = row.get(key, [])
            if not isinstance(values, list) or any(not isinstance(x, str) or len(x) > 10000 for x in values):
                raise ValueError('证据和段落安排必须是文本列表。')
            unit[key] = values
        if any(not store.doc(p, did) or not store.doc(p, did).get('revision') or store.doc(p, did).get('missing') for did in unit['evidence']):
            raise ValueError('证据必须引用本项目已有有效资产 ID。')
        doc = store.doc(p, unit['id'])
        if doc and (doc['stage'] != 4 or not doc['path'].endswith('.md')):
            raise ValueError('单元 ID 已被非正文 Markdown 资产占用。')
        totals[top] += words
        unit['definitionRevision'] = revision(unit)
        # 留下稿件的接受版本，变更后的定义会自然使旧稿进入待修订。
        for key in ['acceptedRevision', 'acceptedPlanRevision', 'acceptedEvidence', 'revisionRequested', 'workState', 'note']:
            if key in old.get(unit['id'], {}):
                unit[key] = old[unit['id']][key]
        result.append(unit)
    check_title_tree([(u['headingLevel'], u['title'].strip()) for u in result])
    order = [list(sections).index(u['section'].split(' / ')[0]) for u in result]
    if order != sorted(order):
        raise ValueError('单元顺序必须遵循最新大纲目录的部分顺序。')
    if sum(totals.values()) > p['wordTarget']:
        raise ValueError('单元预算超过总字数，请先调整总量。')
    if enforce_budget and (totals != sections or sum(totals.values()) != p['wordTarget']):
        raise ValueError('单元预算必须与各章节预算及总字数一致。')
    return result


def evidence_versions(store, p, u):
    return {did: (store.doc(p, did) or {}).get('revision') for did in u['evidence']}


def views(store, p):
    """真实状态从接受版本派生；扫描发现的新内容不会自动通过计划校验。"""
    result = []
    for source in p.get('writingUnits', []):
        if 'definitionRevision' not in source:
            continue
        u = copy.deepcopy(source)
        d = store.doc(p, u['id'])
        file = store.path_for(p, d) if d else None
        body = file.read_text('utf-8') if file and file.is_file() else ''
        u['evidenceRevisions'] = evidence_versions(store, p, u)
        u.update(hasFile=bool(body.strip()), actualWords=word_count(body), path=d['path'] if d else 'writing/units/'+u['id']+'.md')
        if u['targetWords'] == 0:
            u.update(status='written', actualWords=0, contentRevision=u['definitionRevision'])
        else:
            accepted = (d and d.get('revision') and d['revision'] == u.get('acceptedRevision') and u['definitionRevision'] == u.get('acceptedPlanRevision') and u.get('acceptedEvidence') == evidence_versions(store, p, u))
            u['status'] = 'written' if u['hasFile'] and accepted and not u.get('revisionRequested') else ('needs_revision' if u['hasFile'] else 'pending')
            if u.get('workState') in {'writing', 'blocked'}:
                u['status'] = u['workState']
            u['contentRevision'] = d.get('revision') if d else None
        result.append(u)
    return result


def accept(store, p, u, doc_revision, definition_revision, evidence_revisions=None):
    """AI 发布或确认外部编辑时必须明确携带看到的单元计划版本。"""
    if (evidence_revisions or {}) != evidence_versions(store, p, u):
        raise ValueError('单元证据已变化，请重读证据并修订后确认。')
    d = store.doc(p, u['id'])
    if definition_revision != u['definitionRevision'] or not d or d.get('revision') != doc_revision or not doc_revision:
        raise ValueError('单元计划或稿件已变化，请重新读取后确认。')
    body = store.path_for(p, d).read_text('utf-8')
    check_body(u, body)
    if not word_count(body):
        raise ValueError('单元稿件为空。')
    u.update(acceptedRevision=doc_revision, acceptedPlanRevision=definition_revision, acceptedEvidence=evidence_versions(store, p, u))
    for key in ['revisionRequested', 'workState', 'note']:
        u.pop(key, None)


def versions(store, p):
    return {u['id']: u['contentRevision'] for u in views(store, p)}


def ready(store, p):
    if p.get('outlineEnforced') and p.get('unitBudgetRevision') != outline_rules.revision(p):
        raise ValueError('大纲目录或字数已变化，请重新规划单元。')
    rows = views(store, p)
    if not rows or any(u['status'] != 'written' for u in rows):
        raise ValueError('还有缺稿、受阻或待修订的写作单元。')
    check_title_tree([(u['headingLevel'], u['title']) for u in rows])
    for u in rows:
        if u['targetWords']:
            check_body(u, store.path_for(p, store.doc(p, u['id'])).read_text('utf-8'))
    return rows


def current(store, p):
    """全文只对最近一次组装或人工合并确认所涵盖的单元版本有效。"""
    if p.get('outlineEnforced') and (p.get('unitBudgetRevision') != outline_rules.revision(p) or not outline_rules.status(store, p)['consistent']):
        return False
    if not p.get('unitPlanRevision'):
        return True
    manuscript = store.doc(p, 'manuscript')
    if manuscript and not manuscript.get('missing'):
        try:
            check_manuscript(p, store.path_for(p, manuscript).read_text('utf-8'))
        except ValueError:
            return False
    rows = views(store, p)
    return bool(rows) and all(u['status'] == 'written' for u in rows) and p.get('assemblyPlanRevision') == p['unitPlanRevision'] and p.get('assemblyUnits') == versions(store, p)
