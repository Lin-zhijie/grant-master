"""Grant Master 固定检索入口；来源、协议和脚本均属于安装目录长期资产。"""
from pathlib import Path


def bundled():
    """返回恢复后的检索参考目录，不读取用户课题或外部方法库。"""
    return Path(__file__).resolve().parents[1] / 'references/academic-search'


def current():
    """保留方法元数据供 context、迁移与来源追溯使用。"""
    root = bundled()
    return dict(id='academic-search', name='Grant Master 学术检索', revision='native-v1',
                repository='https://github.com/ustc-ai4science/academic-search', license='MIT',
                root=str(root), entry='SKILL.md', entryPath=str(root / 'SKILL.md'))


def instructions():
    """入口与核心协议一起返回并参与阅读指纹，避免只读路由就允许发布。"""
    root = bundled()
    return '\n\n'.join((root / name).read_text('utf-8') for name in ('SKILL.md', 'search-protocol.md'))
