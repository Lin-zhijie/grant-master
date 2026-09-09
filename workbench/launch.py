"""无需 AI 启动工作台；固定用户书架，复用存活服务。"""
import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen


def launch(open_browser=True):
    """连接文件含密钥，只输出地址；日志属于应用数据，不混入研究成果。"""
    root = Path(__file__).resolve().parents[1]
    data = Path.home() / '.grant-master/workbench'
    data.mkdir(parents=True, exist_ok=True)
    connection = data / 'connection.json'

    def alive():
        try:
            info = json.loads(connection.read_text('utf-8'))
            url = info['url']
            if not url.startswith('http://127.0.0.1:'):
                return None
            with urlopen(url + '/api/state', timeout=2) as response:
                json.load(response)
            return url
        except (OSError, ValueError, KeyError):
            return None

    url = alive()
    if not url:
        # 子进程独立运行；关闭启动终端后服务与项目文件仍可使用。
        options = {'start_new_session': True} if os.name != 'nt' else {'creationflags': subprocess.CREATE_NO_WINDOW}
        with (data / 'server.log').open('ab') as log:
            process = subprocess.Popen([sys.executable, str(root / 'workbench/server.py'), '--workspace', str(root)],
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            url = alive()
            if url:
                break
            if process.poll() is not None:
                raise RuntimeError('服务未启动，请查看 ' + str(data / 'server.log'))
            time.sleep(.2)
        if not url:
            raise RuntimeError('启动等待超时，请查看 ' + str(data / 'server.log'))
    if open_browser:
        webbrowser.open(url)
    return {'url': url}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true', help='仅返回 URL，由 Codex 内置浏览器打开')
    parser.add_argument('--url-only', action='store_true', help='输出纯地址供系统启动器使用')
    args = parser.parse_args()
    result = launch(not args.no_browser)
    print(result['url'] if args.url_only else json.dumps(result))
