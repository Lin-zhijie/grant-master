"""通过 Pandoc 和明确的 reference-doc 导出已审阅正文，核查 DOCX 内容。"""
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def valid_reference(path):
    try:
        with zipfile.ZipFile(path) as document:
            tree = ET.fromstring(document.read('word/styles.xml'))
            styles = {el.find(NS+'name').get(NS+'val', '').replace(' ', '').lower() for el in tree.iter(NS+'style') if el.find(NS+'name') is not None}
            return {'normal', 'heading1', 'heading2', 'heading3', 'heading4'} <= styles
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError):
        return False


def convert(source, root, template=None):
    executable = shutil.which('pandoc')
    if not executable:
        raise ValueError('缺少 Pandoc：请在服务所在环境安装 pandoc 后重试导出。')
    template = Path(template) if template else Path(root) / 'preparation/references/Template.docx'
    if not valid_reference(template):
        template = Path(__file__).resolve().parents[1] / 'assets/default_reference.docx'
    if not valid_reference(template):
        raise ValueError('项目模板和内置 reference-doc 都缺少所需样式。')
    # 内置模板是共用工具资产；用户上传的课题模板直接按原位置使用。
    # 临时输出与最终文档分离，失败不会破坏已有交付物。
    with tempfile.TemporaryDirectory(prefix='gm-export-', dir=root) as directory:
        output = Path(directory) / 'proposal.docx'
        reference = Path(directory) / 'reference.docx'
        # Word 可使用本地化 styleId；按样式名称规范化 ID，并同步继承关系。
        # 只转换临时 reference，原模板的字体、段落和版式保持原样。
        with zipfile.ZipFile(template) as source_zip, zipfile.ZipFile(reference, 'w') as target_zip:
            styles = ET.fromstring(source_zip.read('word/styles.xml'))
            mapping = {}
            for el in styles.iter(NS+'style'):
                name = el.find(NS+'name')
                normalized = name.get(NS+'val', '').replace(' ', '').lower() if name is not None else ''
                if normalized == 'normal' or normalized.startswith('heading') and normalized[7:].isdigit():
                    mapping[el.get(NS+'styleId')] = 'Normal' if normalized == 'normal' else 'Heading'+normalized[7:]
            for info in source_zip.infolist():
                content = source_zip.read(info.filename)
                if info.filename.startswith('word/') and info.filename.endswith('.xml'):
                    tree = ET.fromstring(content)
                    for el in tree.iter():
                        if NS+'styleId' in el.attrib:
                            el.set(NS+'styleId', mapping.get(el.get(NS+'styleId'), el.get(NS+'styleId')))
                        if el.tag in {NS+x for x in ['basedOn', 'next', 'link', 'pStyle', 'rStyle', 'tblStyle']} and el.get(NS+'val') in mapping:
                            el.set(NS+'val', mapping[el.get(NS+'val')])
                    content = ET.tostring(tree, encoding='utf-8', xml_declaration=True)
                target_zip.writestr(info, content)
        run = subprocess.run([executable, '--from=gfm', str(source), '--to=docx', '--reference-doc='+str(reference), '--output='+str(output)], capture_output=True, timeout=120)
        if run.returncode:
            raise ValueError('Pandoc 导出失败：'+run.stderr.decode('utf-8', errors='replace')[:1500])
        with zipfile.ZipFile(output) as document:
            tree = ET.fromstring(document.read('word/document.xml'))
            text = ''.join(el.text or '' for el in tree.iter(NS+'t'))
            if not text.strip():
                raise ValueError('导出的 DOCX 没有正文。')
        return output.read_bytes(), str(template)
