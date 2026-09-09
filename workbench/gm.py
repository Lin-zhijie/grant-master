"""GPT 调用工作台的命令行入口；等待只占用进程，不调用模型。

复杂参数通过 --json FILE 传入，避免 shell 转义破坏正文。所有路径以服务
注册的 workspace 为准；正式文档以 context 返回的绝对路径读取。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def request(connection, path, value=None):
    headers = {'Authorization': 'Bearer '+connection['token']}
    if value is not None:
        headers['Content-Type'] = 'application/json'
    req = Request(connection['url']+path, data=json.dumps(value).encode() if value is not None else None, headers=headers)
    try:
        with urlopen(req, timeout=35) as response:
            return json.load(response)
    except HTTPError as error:
        raise ValueError(json.load(error).get('error', str(error))) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection', default=str(Path.home()/'.grant-master/workbench/connection.json'))
    parser.add_argument('command', choices=['changes', 'method', 'list', 'context', 'ack', 'pause', 'create', 'brief', 'publish', 'ask', 'wait', 'progress', 'finish', 'cancel', 'allocate', 'plan-units', 'unit-progress', 'revise-units', 'confirm-assembly', 'paper', 'assemble', 'review', 'export', 'reference'])
    parser.add_argument('--project')
    parser.add_argument('--json', dest='json_file', help='UTF-8 JSON 参数文件')
    parser.add_argument('--id')
    parser.add_argument('--name')
    parser.add_argument('--root')
    parser.add_argument('--title')
    parser.add_argument('--stage', type=int)
    parser.add_argument('--file', help='正文 UTF-8 文件，读取为 body')
    parser.add_argument('--unit-revision', help='单元 definitionRevision，发布计划稿件时必填')
    parser.add_argument('--base', help='context 中的文档 revision；新建时省略')
    parser.add_argument('--wait', action='store_true')
    parser.add_argument('--timeout', type=float, default=0, help='0 表示持续等待；正数超时返回 pending，退出码 3')
    args = parser.parse_args()
    connection = json.loads(Path(args.connection).read_text('utf-8'))
    a = json.loads(Path(args.json_file).read_text('utf-8-sig')) if args.json_file else {}
    for key in ['id', 'name', 'root', 'title', 'stage']:
        value = getattr(args, key)
        if value is not None:
            a[key] = value
    if args.file:
        a['body'] = Path(args.file).read_text('utf-8-sig')
    if args.unit_revision:
        a['unit_revision'] = args.unit_revision
    if args.command in {'publish', 'brief'}:
        a.setdefault('base_revision', args.base)
    if args.command in {'changes', 'method'}:
        result = request(connection, '/api/'+args.command+'?'+urlencode(dict(project=args.project)))
        # 先将完整返回写入工具输出，再确认实际读到的页；中断会留下未消费页。
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        request(connection, '/api/action', dict(project=args.project, action='read-'+args.command, value=dict(receipt=result['receipt'])))
        return 0
    if args.command == 'list':
        data = request(connection, '/api/state')
        result = [dict(id=p['id'], name=p['name'], root=p['root'], stage=p['currentStage'], status=p['status']) for p in data['projects']]
    elif args.command == 'context':
        result = request(connection, '/api/context'+('?'+urlencode(dict(project=args.project)) if args.project else ''))
    elif args.command == 'wait':
        result = dict(id=a['id'], status='pending')
    else:
        result = request(connection, '/api/action', dict(project=args.project, action=args.command, value=a))['result']
    if args.command == 'wait' or args.command == 'ask' and args.wait:
        deadline = time.monotonic()+args.timeout if args.timeout > 0 else float('inf')
        # 断线后同一个问题继续等待；重启不重新投递问题，不构造默认答案。
        while result['status'] == 'pending':
            if result.get('waitState') == 'paused':
                print(json.dumps(result, ensure_ascii=False))
                return 5
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                print(json.dumps(result, ensure_ascii=False))
                return 3
            try:
                connection = json.loads(Path(args.connection).read_text('utf-8'))
                result = request(connection, '/api/question?'+urlencode(dict(id=result['id'], timeout=min(25, remaining))))
            except (URLError, TimeoutError, ConnectionError):
                time.sleep(min(1, max(0, remaining)))
        if result['status'] not in {'answered', 'rejected'}:
            print(json.dumps(result, ensure_ascii=False))
            return 4
    # CLI 实际取得回答后发送接收回执，仍保留未处理状态供中断恢复。
    responses = result.get('responses', []) if isinstance(result, dict) else []
    if args.command in {'wait', 'ask'} and isinstance(result, dict) and result.get('status') in {'answered', 'rejected'}:
        responses = [result]
    for response in responses:
        request(connection, '/api/action', dict(project=response.get('project'), action='receive', value=dict(id=response['id'], answer_revision=response['answerRevision'])))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
