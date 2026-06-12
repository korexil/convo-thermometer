#!/usr/bin/env python3
"""对话温度计 · 第1层：解析chat-logs的markdown为消息流"""
import re
import json
import sys
from pathlib import Path

MSG_HEADER = re.compile(r'^\*\*(.+?)\*\*\s*\((\d{2}:\d{2}(?::\d{2})?)\)\s*$')
CHANNEL_HEADER = re.compile(r'^##\s+(.+)$')
DATE_HEADER = re.compile(r'^#\s+(\d{4}-\d{2}-\d{2})')


def parse_log(path: Path):
    """解析单个日志文件，返回消息列表"""
    date = path.stem  # 文件名即日期
    channel = None
    messages = []
    cur = None

    for line in path.read_text(encoding='utf-8').splitlines():
        m = DATE_HEADER.match(line)
        if m:
            date = m.group(1)
            continue
        m = CHANNEL_HEADER.match(line)
        if m:
            channel = m.group(1).strip()
            continue
        m = MSG_HEADER.match(line)
        if m:
            if cur:
                cur['text'] = cur['text'].strip()
                messages.append(cur)
            cur = {
                'date': date,
                'channel': channel,
                'speaker': m.group(1),
                'time': m.group(2),
                'text': '',
            }
            continue
        if cur is not None:
            cur['text'] += line + '\n'

    if cur:
        cur['text'] = cur['text'].strip()
        messages.append(cur)
    return messages


def parse_all(log_dir: Path):
    out = []
    for f in sorted(log_dir.glob('*.md')):
        out.extend(parse_log(f))
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('用法: python3 parser.py <chat-log目录>')
    msgs = parse_all(Path(sys.argv[1]))
    json.dump(msgs, sys.stdout, ensure_ascii=False, indent=1)
    print(f"\n# {len(msgs)} messages parsed", file=sys.stderr)
