#!/usr/bin/env python3
"""Strip the radar/contribution-mix chart from generated 3D contrib SVGs.

The github-profile-3d-contrib action bakes a radar chart (Commit/Issue/
PullReq/Review/Repo) into every variant as a top-level <g> element whose
descendants carry class="axis". This removes that group, leaving the 3D
blocks, language donut, and contribution counts intact. Fail-safe: files
that don't parse or have no radar group are left untouched.
"""
import glob
import xml.etree.ElementTree as ET

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)


def strip_radar(path):
    tree = ET.parse(path)
    root = tree.getroot()
    removed = 0
    for child in list(root):
        if not child.tag.endswith('g'):
            continue
        if any('axis' in (el.get('class') or '') for el in child.iter()):
            root.remove(child)
            removed += 1
    if removed:
        tree.write(path, encoding='utf-8', xml_declaration=True)
    print(f"{path}: removed {removed} radar group(s)")


for svg in sorted(glob.glob('profile-3d-contrib/*.svg')):
    try:
        strip_radar(svg)
    except Exception as exc:
        print(f"{svg}: skipped ({exc})")
