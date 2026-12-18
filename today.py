import os
import json
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

USER_NAME = os.environ.get('USER_NAME', 'ACYok')
START_DATE = date(2005, 7, 14)
API = 'https://api.github.com'
TZ = timezone(timedelta(hours=8))

ROOT = Path(__file__).resolve().parent
SVG_NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG_NS)

LEFT_W = 22
RIGHT_W = 38
TOTAL_W = LEFT_W + 3 + RIGHT_W


def request(url):
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': USER_NAME,
    }
    token = os.environ.get('ACCESS_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def humanize_age(start, today):
    years = today.year - start.year
    months = today.month - start.month
    days = today.day - start.day
    if days < 0:
        months -= 1
        last_day_of_prev_month = date(today.year, today.month, 1) - timedelta(days=1)
        days += last_day_of_prev_month.day
    if months < 0:
        years -= 1
        months += 12
    parts = []
    for value, unit in ((years, 'year'), (months, 'month'), (days, 'day')):
        if value:
            parts.append(f"{value} {unit}{'s' if value != 1 else ''}")
    return ', '.join(parts) or '0 days'


def fetch_repos():
    repos = []
    page = 1
    while True:
        batch = request(f'{API}/users/{USER_NAME}/repos?per_page=100&type=owner&page={page}')
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def fetch_commits():
    items = []
    total = 0
    page = 1
    while True:
        batch = request(
            f'{API}/search/commits?q=author:{USER_NAME}&sort=committer-date&order=desc'
            f'&per_page=100&page={page}'
        )
        page_items = batch.get('items', [])
        total = batch.get('total_count', total)
        items.extend(page_items)
        if len(page_items) < 100 or page >= 10:
            break
        page += 1
    return items, total


def fetch_languages(repos):
    totals = Counter()
    for repo in repos:
        if not repo['fork']:
            totals.update(request(f"{API}/repos/{repo['full_name']}/languages"))
    return totals


def activity_stats(items, today):
    times = [
        datetime.fromisoformat(item['commit']['author']['date'].replace('Z', '+00:00')).astimezone(TZ)
        for item in items
    ]
    days = {t.date() for t in times}
    streak = 0
    day = today if today in days else today - timedelta(days=1)
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous and (day - previous).days == 1 else 1
        longest = max(longest, run)
        previous = day
    hours = Counter(t.hour for t in times)
    start = max(range(24), key=lambda h: sum(hours[(h + k) % 24] for k in range(4)))
    window = sum(hours[(start + k) % 24] for k in range(4))
    latest_time, latest_item = max(zip(times, items), key=lambda pair: pair[0])
    recent = sum(1 for t in times if (today - t.date()).days < 30)
    return {
        'streak_data': f'{streak} days (best {longest})',
        'peak_data': f'{start:02d}:00-{(start + 4) % 24:02d}:00 ({window / len(times):.0%} of commits)',
        'days_data': f'{len(days)} days, {len(times) / len(days):.1f} commits/day',
        'recent_data': f'{recent} commits',
        'last_data': f"{latest_time:%Y-%m-%d %H:%M} ({latest_item['repository']['name']})",
    }


def language_stats(repos, totals):
    total = sum(totals.values())
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:3]
    counts = Counter(r['language'] for r in repos if not r['fork'] and r['language'])
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    return {
        'code_data': ', '.join(f'{name} {size / total:.0%}' for name, size in top),
        'lang_data': ', '.join(f'{name} x{count}' for name, count in ranked),
    }


def fetch_stats():
    today = datetime.now(TZ).date()
    user = request(f'{API}/users/{USER_NAME}')
    repos = fetch_repos()
    items, total_commits = fetch_commits()
    stats = {
        'age_data': humanize_age(START_DATE, today),
        'repo_data': f"{user['public_repos']:,}",
        'star_data': f"{sum(r.get('stargazers_count', 0) for r in repos):,}",
        'fork_data': f"{sum(r.get('forks_count', 0) for r in repos):,}",
        'commit_data': f'{total_commits:,}',
        'follower_data': f"{user['followers']:,}",
        'following_data': f"{user['following']:,}",
    }
    stats.update(activity_stats(items, today))
    stats.update(language_stats(repos, fetch_languages(repos)))
    return stats


# Consolas at 16px is widened to 109% by the SVG's @font-face (advance ~9.55px), while
# CJK glyphs are missing from Consolas and fall back to a system font at 1em (16px).
CHAR_ADVANCE = 9.55
CJK_ADVANCE = 16.0


def display_width(text):
    px = sum(CJK_ADVANCE if ord(ch) > 0x2E7F else CHAR_ADVANCE for ch in text)
    return px / CHAR_ADVANCE


def kv(label, value, width=TOTAL_W, lead='. '):
    prefix = f'{lead}{label}:'
    padding = round(width - display_width(prefix) - display_width(value) - 2)
    dots = ' ' + '.' * max(1, padding) + ' '
    segments = []
    if lead:
        segments.append((lead, 'cc'))
    segments += [(label, 'key'), (':', None), (dots, 'cc'), (value, 'value')]
    return segments


def two_col(left_label, left_value, right_label, right_value):
    return kv(left_label, left_value, LEFT_W) + [(' | ', None)] + kv(right_label, right_value, RIGHT_W, lead='')


def section(title):
    return [(title + ' ' + '-' * (TOTAL_W - len(title) - 1), None)]


def build_lines(stats):
    return [
        [('jiangfeng@yok ' + '-' * (TOTAL_W - len('jiangfeng@yok ')), None)],
        kv('Host', 'ChangSha,China'),
        kv('Role', '全栈开发 · AI 应用工程化'),
        kv('Uptime', stats['age_data']),
        [('.', 'cc')],
        section('- Activity'),
        kv('Streak', stats['streak_data']),
        kv('Peak Hours', stats['peak_data']),
        kv('Active Days', stats['days_data']),
        kv('Last 30 Days', stats['recent_data']),
        kv('Last Commit', stats['last_data']),
        [('.', 'cc')],
        section('- Languages'),
        kv('By Code', stats['code_data']),
        kv('By Repo', stats['lang_data']),
        [('.', 'cc')],
        section('- Contact'),
        kv('Website', 'www.jiangyijiu.cn'),
        kv('Email', '15580719875@163.com'),
        kv('GitHub', USER_NAME),
        kv('CSDN', 'yok714'),
        [('.', 'cc')],
        section('- GitHub Stats'),
        two_col('Repos', stats['repo_data'], 'Stars', stats['star_data']),
        two_col('Commits', stats['commit_data'], 'Followers', stats['follower_data']),
        two_col('Forks', stats['fork_data'], 'Following', stats['following_data']),
    ]


def render_svg(path, lines):
    tree = ET.parse(path)
    root = tree.getroot()
    text_el = next(
        el for el in root.findall(f'{{{SVG_NS}}}text')
        if el.get('x') == '390'
    )
    for child in list(text_el):
        text_el.remove(child)
    for index, segments in enumerate(lines):
        y = 30 + index * 20
        for seg_index, (content, cls) in enumerate(segments):
            attrs = {}
            if seg_index == 0:
                attrs['x'] = '390'
                attrs['y'] = str(y)
            if cls:
                attrs['class'] = cls
            el = ET.SubElement(text_el, f'{{{SVG_NS}}}tspan', attrs)
            el.text = content
    tree.write(path, encoding='utf-8', xml_declaration=True)


def main():
    stats = fetch_stats()
    lines = build_lines(stats)
    for name in ('dark_mode.svg', 'light_mode.svg'):
        path = ROOT / name
        render_svg(path, lines)
        print('updated', path)


if __name__ == '__main__':
    main()
