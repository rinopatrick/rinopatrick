#!/usr/bin/env python3
"""Post-process generated profile SVGs.

1. Strip the radar/contribution-mix chart (Commit/Issue/PullReq/Review/Repo):
   baked into every 3D variant as a top-level <g> whose descendants carry
   class="axis".
2. Query one canonical cumulative contribution total for this run and write it
   into both the 3D contribution SVGs and the generated streak cards. The
   visuals are still snapshots, but every card in the same run displays the
   same total instead of querying at slightly different times.

Fail-safe: files that don't parse are left untouched. If GraphQL fails, the
script falls back to the total already present in the generated streak card;
if both fail, the radar strip still runs.
"""
import glob
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

NS = 'http://www.w3.org/2000/svg'
T = '{%s}' % NS
ET.register_namespace('', NS)

STREAK_TOTAL_RE = re.compile(
    r'(<!--\s*Total Contributions big number\s*-->.*?<text\b[^>]*>)(.*?)(</text>)',
    re.DOTALL,
)


def strip_radar(root):
    removed = 0
    for child in list(root):
        if not child.tag.endswith('g'):
            continue
        if any('axis' in (el.get('class') or '') for el in child.iter()):
            root.remove(child)
            removed += 1
    return removed


def patch_count(root, cumulative):
    """Find the group holding the 'contributions' label and replace the first
    digits-only text in it with the cumulative total."""
    for grp in root.iter(T + 'g'):
        texts = [el for el in grp.iter(T + 'text')]
        if not any((el.text or '').strip() == 'contributions' for el in texts):
            continue
        for el in texts:
            if (el.text or '').strip().isdigit():
                el.text = str(cumulative)
                return True
    return False


def graphql(token, query):
    req = urllib.request.Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': query}).encode(),
        headers={
            'Authorization': 'Bearer ' + token,
            'Content-Type': 'application/json',
            'User-Agent': 'profile-svg-postprocess',
        })
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def cumulative_contributions(token, username):
    q = 'query { user(login: "%s") { createdAt } }' % username
    data = graphql(token, q)
    created_year = int(data['data']['user']['createdAt'][:4])

    import datetime
    now_year = datetime.datetime.now(datetime.timezone.utc).year

    parts = []
    for year in range(created_year, now_year + 1):
        parts.append(
            'y%d: contributionsCollection(from: "%d-01-01T00:00:00Z", '
            'to: "%d-12-31T23:59:59Z") '
            '{ contributionCalendar { totalContributions } }' % (year, year, year))
    q = 'query { user(login: "%s") { %s } }' % (username, ' '.join(parts))
    data = graphql(token, q)
    user = data['data']['user']
    return sum(user['y%d' % year]['contributionCalendar']['totalContributions']
               for year in range(created_year, now_year + 1))


def extract_streak_total(path):
    try:
        raw = open(path, encoding='utf-8').read()
    except OSError:
        return None
    match = STREAK_TOTAL_RE.search(raw)
    if not match:
        return None
    digits = re.sub(r'[^0-9]', '', match.group(2))
    return int(digits) if digits else None


def patch_streak_count(path, cumulative):
    raw = open(path, encoding='utf-8').read()
    formatted = '{:,}'.format(cumulative)
    updated, count = STREAK_TOTAL_RE.subn(
        lambda match: match.group(1) + formatted + match.group(3),
        raw,
        count=1,
    )
    if count and updated != raw:
        with open(path, 'w', encoding='utf-8', newline='') as handle:
            handle.write(updated)
    return bool(count)


def main():
    token = os.environ.get('GITHUB_TOKEN', '')
    username = os.environ.get('USERNAME', '')
    cumulative = None
    if token and username:
        try:
            cumulative = cumulative_contributions(token, username)
            print('canonical cumulative contributions: %d' % cumulative)
        except Exception as exc:
            print('graphql canonical count failed: %s' % exc)
    else:
        print('GITHUB_TOKEN/USERNAME not set')

    if cumulative is None:
        for fallback in ('profile/streak-light.svg', 'profile/streak-dark.svg'):
            cumulative = extract_streak_total(fallback)
            if cumulative is not None:
                print('using streak card fallback count: %d' % cumulative)
                break

    for svg in sorted(glob.glob('profile-3d-contrib/*.svg')):
        try:
            tree = ET.parse(svg)
            root = tree.getroot()
            removed = strip_radar(root)
            patched = patch_count(root, cumulative) if cumulative is not None else False
            if removed or patched:
                tree.write(svg, encoding='utf-8', xml_declaration=True)
            print('%s: radar removed=%d, count patched=%s' % (svg, removed, patched))
        except Exception as exc:
            print('%s: skipped (%s)' % (svg, exc))

    for svg in sorted(glob.glob('profile/streak*.svg')):
        try:
            patched = patch_streak_count(svg, cumulative) if cumulative is not None else False
            print('%s: streak count patched=%s' % (svg, patched))
        except Exception as exc:
            print('%s: skipped (%s)' % (svg, exc))


if __name__ == '__main__':
    sys.exit(main())
