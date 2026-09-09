"""申请书体量与目录规则：各视图按用户最新修改协调，发布结果必须一致。"""
from decimal import Decimal, ROUND_FLOOR
import hashlib
import json
import re

DEFAULT = [('立项依据', 30), ('研究内容', 45), ('研究基础', 15), ('其他说明', 10)]


def configure(target, rows=None):
    """允许部分分配；整数预算向下取整，比例合计100%时分配舍入余数。"""
    if type(target) is not int or not 500 <= target <= 100000:
        raise ValueError('总字数必须为 500–100000 的整数。')
    rows = rows if rows is not None else [dict(title=t, ratio=r) for t, r in DEFAULT]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 40:
        raise ValueError('请设置 1–40 个大纲部分。')
    result, ratios = [], []
    for row in rows:
        title = row.get('title')
        if not isinstance(title, str) or not title.strip() or len(title) > 100 or any(x['title'] == title.strip() for x in result):
            raise ValueError('大纲部分名称必须非空且不重复。')
        if 'ratio' in row:
            try:
                ratio = Decimal(str(row['ratio']))
                if not ratio.is_finite() or not 0 <= ratio <= 100:
                    raise ValueError()
                words = int((Decimal(target)*ratio/100).to_integral_value(rounding=ROUND_FLOOR))
            except Exception as error:
                raise ValueError('分配比例必须为 0–100。') from error
        else:
            words = row.get('words')
            if type(words) is not int or words < 0:
                raise ValueError('章节字数必须为非负整数。')
            ratio = Decimal(words)*100/target
        ratios.append(ratio)
        result.append(dict(title=title.strip(), words=words, ratio=float(ratio)))
    if sum(ratios) > 100 or sum(x['words'] for x in result) > target:
        raise ValueError('分配超过总量，请降低比例或增加总字数。')
    if sum(ratios) == 100:
        # 把舍入余数分给比例最大的部分，避免出现只有舍入造成的未分配。
        result[max(range(len(result)), key=lambda i: ratios[i])]['words'] += target-sum(x['words'] for x in result)
    return result


def revision(p):
    data = [p['wordTarget'], [(a['title'], a['words']) for a in p['allocations']]]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def normalize(title):
    title = re.sub(r'^\s*(?:第[一二三四五六七八九十百\d]+[章节部分]+|[一二三四五六七八九十百\d]+[、.．)）:]|[（(][一二三四五六七八九十百\d]+[)）])\s*', '', title)
    return re.sub(r'[\s*`：:]+', '', title)


def status(store, p):
    """以报告章节顺序与预算依据检查一致性，用户最新修改决定调整方向。"""
    remaining = p['wordTarget']-sum(a['words'] for a in p['allocations'])
    warnings = []
    if remaining:
        warnings.append(f'还有 {remaining} 字未分配到大纲部分。')
    doc = store.doc(p, 'outline')
    if not doc or doc.get('missing'):
        warnings.append('尚未生成与当前目录一致的大纲报告。')
    else:
        body = store.path_for(p, doc).read_text('utf-8')
        headings = [(len(m[1]), normalize(m[2])) for m in re.finditer(r'^(#{1,6})\s+(.+)$', body, re.M)]
        expected = [normalize(a['title']) for a in p['allocations']]
        found = False
        for level in range(1, 7):
            titles = [title for depth, title in headings if depth == level]
            if expected[0] in titles and titles[titles.index(expected[0]):] == expected:
                found = True
                break
        if not found:
            warnings.append('报告中的大纲部分名称或顺序与设定不一致。')
        # 每个大纲部分必须在标题后的预算行声明相同字数，不能只提交版本号。
        for a in p['allocations']:
            match = next((m for m in re.finditer(r'^(#{1,6})\s+(.+)$', body, re.M) if normalize(m[2]) == normalize(a['title'])), None)
            section = body[match.end():] if match else ''
            section = re.split(r'^#{1,6}\s+', section, maxsplit=1, flags=re.M)[0]
            budget = re.search(r'目标字数[：:]\s*([\d,]+)\s*字', section)
            if not budget or int(budget[1].replace(',', '')) != a['words']:
                warnings.append('报告中“'+a['title']+'”的目标字数与设定不一致或未声明。')
        if p.get('outlineBasis') != revision(p):
            warnings.append('报告尚未按当前目录和字数版本确认。')
    return dict(revision=revision(p), unallocated=remaining, consistent=not warnings, warnings=warnings)
