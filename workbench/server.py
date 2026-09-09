"""仅监听回环地址的工作台 HTTP 服务，网页同源操作，GPT 使用本地凭据。"""
import argparse
import json
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, unquote

from store import Store, Conflict, ALLOWED, TEXT, atomic, bounded, local_path

SITE = Path(__file__).resolve().parent / 'site'


def open_folder(path):
    """让服务宿主的文件管理器打开实际项目目录。"""
    if not path.is_dir():
        raise ValueError('项目目录不存在。')
    if os.name == 'nt':
        os.startfile(str(path))
        return
    if os.environ.get('WSL_DISTRO_NAME'):
        converted = subprocess.run(['wslpath', '-w', str(path)], capture_output=True, text=True, check=True)
        command = ['explorer.exe', converted.stdout.strip()]
    else:
        command = ['open' if sys.platform == 'darwin' else 'xdg-open', str(path)]
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def make_server(workspace, data, port=8767, seed=True):
    store = Store(workspace, data, seed)
    token = secrets.token_urlsafe(32)
    stop = threading.Event()
    store.stop = stop

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, format, *args):
            # 不记录参数，避免问题内容或项目路径落入访问日志。
            pass

        def send(self, status, value, kind='application/json; charset=utf-8'):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; font-src 'self' blob:; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'self' https://www.usenix.org; frame-src 'self' https://www.usenix.org; base-uri 'none'; frame-ancestors 'self'")
            self.end_headers()
            self.wfile.write(body)

        def auth(self, write=False):
            host = self.headers.get('Host', '')
            if host not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
                raise PermissionError('只允许本机访问。')
            origin = self.headers.get('Origin')
            if origin is not None and origin != 'http://'+host:
                raise PermissionError('不允许跨站请求。')
            human = origin == 'http://'+host
            agent = secrets.compare_digest(self.headers.get('Authorization', ''), 'Bearer '+token)
            if write and (not human and not agent):
                raise PermissionError('需要同源网页或本地 GPT 凭据。')
            if write and not self.headers.get('Content-Type', '').startswith('application/json'):
                raise ValueError('请求必须是 JSON。')
            return human, agent

        def do_GET(self):
            try:
                _, agent = self.auth()
                url = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                if url.path in {'/api/changes', '/api/method'}:
                    return self.send(200, store.read_updates(q['project'], url.path.rsplit('/',1)[1], int(q['after']) if 'after' in q else None, agent))
                if url.path == '/api/guidance':
                    from store import STAGES
                    stage = int(q['stage'])
                    if stage not in range(5):
                        raise ValueError('阶段必须为 0–4。')
                    with store.lock:
                        project = store.project(q['project'])
                        path = store.guidance_path(STAGES[stage])
                        return self.send(200, dict(body=path.read_text('utf-8'), path=str(path)))
                if url.path == '/api/state':
                    return self.send(200, store.snapshot())
                if url.path == '/api/context':
                    return self.send(200, store.context(q.get('project')))
                if url.path == '/api/question':
                    return self.send(200, store.wait(q['id'], float(q.get('timeout', 0))))
                if url.path == '/api/events':
                    return self.events()
                if url.path == '/api/asset':
                    with store.lock:
                        p = store.project(q['project'])
                        d = store.doc(p, q['id'])
                        if not d:
                            raise ValueError('资产不存在。')
                        path = store.path_for(p, d)
                        content = path.read_bytes()
                    return self.send(200, content, mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                if url.path == '/api/workspace':
                    relative = q.get('dir', '')
                    folder = bounded(store.workspace, relative)
                    entries = []
                    for item in folder.iterdir():
                        if item.name.startswith('.') or item.name in {'node_modules', '__pycache__', 'vendor'}:
                            continue
                        try:
                            bounded(store.workspace, item.relative_to(store.workspace))
                            if item.is_dir() or item.suffix.lower() in ALLOWED:
                                entries.append(dict(name=item.name, path=item.relative_to(store.workspace).as_posix(), directory=item.is_dir(), size=item.stat().st_size))
                        except (ValueError, OSError):
                            continue
                    return self.send(200, dict(root=str(store.workspace), dir=relative, entries=sorted(entries, key=lambda e: (not e['directory'], e['name']))))
                if url.path == '/api/file':
                    path = bounded(store.workspace, q['path'])
                    if path.suffix.lower() not in ALLOWED or path.stat().st_size > 50*1024*1024:
                        raise ValueError('文件类型或大小不支持。')
                    if path.suffix.lower() in TEXT:
                        return self.send(200, dict(text=path.read_text('utf-8-sig'), path=q['path']))
                    return self.send(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                path = bounded(SITE, unquote(url.path).lstrip('/') or 'index.html')
                if not path.is_file() or path.suffix not in {'.html', '.css', '.js', '.mjs', '.bcmap', '.pfb', '.ttf', '.wasm'}:
                    return self.send(404, dict(error='页面不存在。'))
                kind = 'text/javascript' if path.suffix in {'.js', '.mjs'} else mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                self.send(200, path.read_bytes(), kind+('; charset=utf-8' if kind.startswith('text/') else ''))
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as error:
                self.error(error)

        def events(self):
            """每次连接先发送当前版本，客户端完整重读即可补偿离线事件。"""
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'close')
            self.end_headers()
            revision = -1
            while not stop.is_set():
                with store.changed:
                    if store.state['revision'] == revision:
                        store.changed.wait(10)
                    current = store.state['revision']
                payload = f'id: {current}\ndata: {current}\n\n' if current != revision else ': heartbeat\n\n'
                self.wfile.write(payload.encode())
                self.wfile.flush()
                revision = current

        def do_POST(self):
            try:
                human, agent = self.auth(write=True)
                if self.path != '/api/action':
                    return self.send(404, dict(error='接口不存在。'))
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length < 8*1024*1024:
                    raise ValueError('请求大小不支持。')
                a = json.loads(self.rfile.read(length))
                kind = a['action']
                if not isinstance(a.get('value', {}), dict):
                    raise ValueError('value 必须是对象。')
                if human and kind not in {'plan-units', 'files', 'folders', 'openFolder', 'relocate', 'create', 'archive', 'delete', 'brief', 'publish', 'reference', 'paper', 'removeReference', 'removePaper', 'allocate', 'checkReview', 'answer', 'pause', 'cancel'}:
                    raise PermissionError('执行与验证由 GPT 调用。')
                value = a.get('value', {})
                if kind == 'files':
                    # 全盘浏览仅经授权动作提供，不开放任意路径的 GET 下载。
                    folder = local_path(value.get('path') or Path.home().anchor)
                    entries = []
                    for item in folder.iterdir():
                        try:
                            if item.is_dir() or item.suffix.lower() in ALLOWED:
                                entries.append(dict(name=item.name, path=str(item.resolve()), directory=item.is_dir(), size=item.stat().st_size))
                        except OSError:
                            continue
                    result = dict(root=folder.anchor, dir=str(folder), parent=str(folder.parent), entries=sorted(entries, key=lambda e: (not e['directory'], e['name'].casefold())))
                elif kind == 'folders':
                    folder = local_path(value.get('path') or str(store.workspace))
                    entries = []
                    for item in folder.iterdir():
                        try:
                            if item.is_dir() and not item.name.startswith('.'):
                                entries.append(dict(name=item.name, path=str(item.resolve())))
                        except OSError:
                            continue
                    result = dict(path=str(folder), parent=str(folder.parent), entries=sorted(entries, key=lambda e: e['name'].casefold()))
                elif kind == 'openFolder':
                    with store.lock:
                        path = Path(store.project(a['project'])['root'])
                        open_folder(path)
                    result = dict(root=str(path))
                else:
                    result = store.action(a.get('project'), kind, value, human=human)
                saved = next((p for p in store.state['projects'] if p['id'] == (result.get('id') if kind == 'create' and isinstance(result, dict) else a.get('project'))), None)
                import change_log
                notice = dict(saved['lastUserChange'], project=saved['id'], name=saved['name']) if human and kind in change_log.TITLES and saved and saved.get('lastUserChange') else None
                self.send(200, dict(result=result, revision=store.state['revision'], savedChange=notice))
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as error:
                self.error(error)

        def error(self, error):
            code = 409 if isinstance(error, Conflict) else 403 if isinstance(error, PermissionError) else 400 if isinstance(error, (ValueError, KeyError, TypeError, OSError)) else 500
            self.send(code, dict(error=str(error)))

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    server.store, server.token, server.stop_event = store, token, stop

    def monitor():
        while not stop.wait(1):
            try:
                store.scan()
            except (OSError, ValueError):
                # 文件重命名/写入中的短暂不可读状态，下轮继续核对。
                continue

    threading.Thread(target=monitor, daemon=True).start()
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', default=os.getcwd())
    parser.add_argument('--data', help='书架数据目录，默认 ~/.grant-master/workbench')
    parser.add_argument('--port', type=int, default=8767)
    parser.add_argument('--no-demo', action='store_true')
    args = parser.parse_args()
    workspace = Path(args.workspace).resolve()
    data = Path(args.data).resolve() if args.data else Path.home() / '.grant-master/workbench'
    data.mkdir(parents=True, exist_ok=True)
    # 操作系统锁随进程退出释放；不会因残留 PID 文件拒绝重启。
    lease = (data / 'server.lock').open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            lease.seek(0)
            if lease.read(1) == b'':
                lease.write(b'0'); lease.flush()
            lease.seek(0)
            msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lease.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit('此数据目录已有服务在运行。')
    # 首次启用固定书架时接收本工作目录的注册记录，文件位置和用户编辑保持原样。
    legacy = workspace / '.grant-master/state.json'
    if not args.data and not (data / 'state.json').exists() and legacy.is_file():
        atomic(data / 'state.json', legacy.read_bytes())
    server = make_server(workspace, data, args.port, not args.no_demo)
    connection = dict(url=f'http://127.0.0.1:{server.server_port}', token=server.token, data=str(data), workspace=str(workspace))
    connection_path = workspace / '.grant-master/connection.json'
    atomic(connection_path, json.dumps(connection).encode())
    atomic(data / 'connection.json', json.dumps(connection).encode())
    if os.name != 'nt':
        connection_path.chmod(0o600)
        (data / 'connection.json').chmod(0o600)
    print(connection['url'], flush=True)
    print('GPT connection: '+str(connection_path), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop_event.set()
        server.server_close()
        lease.close()


if __name__ == '__main__':
    main()
