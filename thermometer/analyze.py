#!/usr/bin/env python3
"""对话温度计 · 第2+3层：元数据特征 + 按日聚合 + markdown报告
零LLM成本。曲线先于分数：输出四个维度的每日序列。
"""
import re
import sys
import statistics as st
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).parent))
from parser import parse_all

EMOJI = re.compile(
    '[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F0FF❤️]'
)
NEW_ROUND_GAP = 30  # 间隔超过30分钟视为新一轮对话
SPARK = '▁▂▃▄▅▆▇█'


def hhmm_to_min(t):
    """支持 HH:MM 和 HH:MM:SS，统一返回分钟（带小数，秒级精度）"""
    p = [int(x) for x in t.split(':')]
    if len(p) == 3:
        return p[0] * 60 + p[1] + p[2] / 60.0
    return p[0] * 60 + p[1]


def has_seconds(t):
    return t.count(':') == 2


def sparkline(values, lo=None, hi=None):
    if not values:
        return ''
    lo = min(values) if lo is None else lo
    hi = max(values) if hi is None else hi
    span = (hi - lo) or 1
    return ''.join(SPARK[min(7, int((v - lo) / span * 7.999))] for v in values)


def day_features(msgs):
    """单日特征。msgs须按时间排序、同一日期。"""
    f = {}
    f['n_msgs'] = len(msgs)
    if not msgs:
        return f

    times = [hhmm_to_min(m['time']) for m in msgs]
    by_speaker = defaultdict(list)
    for m in msgs:
        by_speaker[m['speaker']].append(m)

    # 热度：活跃小时数内的消息密度
    active_hours = len({int(t // 60) for t in times})
    f['active_hours'] = active_hours
    f['heat'] = round(len(msgs) / active_hours, 1)

    # 响应：说话人切换处的间隔中位数（分钟）
    reply_gaps = []
    rounds = 1
    serves = defaultdict(int)
    serves[msgs[0]['speaker']] += 1
    for prev, cur in zip(msgs, msgs[1:]):
        gap = hhmm_to_min(cur['time']) - hhmm_to_min(prev['time'])
        if gap < 0:
            continue  # 跨天/乱序，跳过
        if gap > NEW_ROUND_GAP:
            rounds += 1
            serves[cur['speaker']] += 1
            continue
        if cur['speaker'] != prev['speaker']:
            reply_gaps.append(gap)
    f['median_reply_gap'] = round(st.median(reply_gaps), 1) if reply_gaps else None
    f['rounds'] = rounds

    # 平衡：发球权与字数占比（以A方为基准）
    total_serves = sum(serves.values()) or 1
    f['serve_a'] = round(serves.get(day_features.A, 0) / total_serves, 2)
    chars = {s: sum(len(m['text']) for m in ms) for s, ms in by_speaker.items()}
    total_chars = sum(chars.values()) or 1
    f['chars_a'] = round(chars.get(day_features.A, 0) / total_chars, 2)

    # 起伏：表情密度 + 长度离散度
    f['emoji_per_msg'] = round(sum(len(EMOJI.findall(m['text'])) for m in msgs) / len(msgs), 2)
    lens = [len(m['text']) for m in msgs]
    f['len_cv'] = round(st.pstdev(lens) / (st.mean(lens) or 1), 2)  # 变异系数

    # 连发：同一人连续消息的最长串
    best = run = 1
    for prev, cur in zip(msgs, msgs[1:]):
        run = run + 1 if cur['speaker'] == prev['speaker'] else 1
        best = max(best, run)
    f['max_burst'] = best

    # 小时分布（画日内曲线用）
    hourly = [0] * 24
    for t in times:
        hourly[int(t // 60)] += 1
    f['hourly'] = hourly
    return f


def top2_speakers(msgs):
    """自动识别消息数最多的两个说话人"""
    from collections import Counter
    c = Counter(m['speaker'] for m in msgs)
    return [s for s, _ in c.most_common(2)]


def report(log_dir: Path, speakers=None):
    msgs = parse_all(log_dir)
    if not msgs:
        return '# 对话温度计 · 元数据层报告\n\n未找到可分析的消息。'
    if speakers is None:
        speakers = top2_speakers(msgs)
    if not speakers:
        return '# 对话温度计 · 元数据层报告\n\n未找到可分析的说话人。'
    A, B = speakers[0], speakers[1] if len(speakers) > 1 else '(无)'
    msgs = [m for m in msgs if m['speaker'] in (A, B)]
    by_date = defaultdict(list)
    for m in msgs:
        by_date[m['date']].append(m)

    days = sorted(by_date)
    day_features.A = A
    feats = {d: day_features(sorted(by_date[d], key=lambda m: m['time'])) for d in days}

    lines = ['# 对话温度计 · 元数据层报告', '']
    lines.append(f'数据范围：{days[0]} ~ {days[-1]}，共 {len(msgs)} 条消息（{A} × {B}）')
    lines.append('')
    lines.append(f'| 日期 | 消息数 | 热度(条/活跃时) | 响应(中位分钟) | 发球·{A} | 字数·{A} | 表情/条 | 长度波动 | 最长连发 |')
    lines.append('|------|--------|----------------|----------------|-----------|-----------|---------|----------|----------|')
    for d in days:
        f = feats[d]
        lines.append(
            f"| {d} | {f['n_msgs']} | {f['heat']} | {f['median_reply_gap']} | "
            f"{f['serve_a']} | {f['chars_a']} | {f['emoji_per_msg']} | {f['len_cv']} | {f['max_burst']} |")

    lines += ['', '## 趋势曲线（按日）', '']
    for key, label in [('n_msgs', '热度·消息量'), ('median_reply_gap', '响应间隔(低=快)'),
                       ('serve_a', f'发球·{A}占比'), ('emoji_per_msg', '起伏·表情密度')]:
        vals = [feats[d][key] or 0 for d in days]
        lines.append(f'- {label}: `{sparkline(vals)}`  ({vals[0]} → {vals[-1]})')

    lines += ['', '## 日内节奏（每天的小时分布）', '']
    for d in days:
        lines.append(f'- {d}: `{sparkline(feats[d]["hourly"], lo=0)}`')

    # 异动检测：相对前3日均值偏离超过50%的指标
    lines += ['', '## 异动点（相对前3日均值偏离>50%）', '']
    found = False
    for i, d in enumerate(days[3:], start=3):
        for key, label in [('n_msgs', '消息量'), ('median_reply_gap', '响应间隔'), ('emoji_per_msg', '表情密度')]:
            prev = [feats[x][key] for x in days[i-3:i] if feats[x][key]]
            cur = feats[d][key]
            if not prev or not cur:
                continue
            base = sum(prev) / len(prev)
            if base and abs(cur - base) / base > 0.5:
                arrow = '↑' if cur > base else '↓'
                lines.append(f'- {d} {label} {arrow} （{base:.1f} → {cur}）')
                found = True
    if not found:
        lines.append('- 无')

    return '\n'.join(lines)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='对话温度计：两个人对话的情绪动态分析（零LLM成本）')
    ap.add_argument('log_dir', help='chat log目录（markdown格式，见examples/）')
    ap.add_argument('--speakers', help='指定双方，如 "A,B"（默认自动识别消息最多的两人）')
    args = ap.parse_args()
    sp = args.speakers.split(',') if args.speakers else None
    print(report(Path(args.log_dir), sp))
