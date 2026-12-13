#!/usr/bin/env python3
"""Keep the standalone HTML build reproducible; no Node or server needed."""
from pathlib import Path
import argparse
import re
parser = argparse.ArgumentParser()
parser.add_argument('--check', action='store_true', help='Fail if generated HTML is stale')
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
p = root / 'index.html'
text = p.read_text(encoding='utf-8')
out = text
for prefix, kind, file in [('Q2', 'CSS', 'workspace-v2.css'), ('Q2', 'JS', 'workspace-v2.js'), ('AI EVIDENCE', 'JS', 'ai-evidence.js')]:
    marker = re.compile(r'(/\* ' + prefix + ' ' + kind + r' START \*/\n).*?(\n/\* ' + prefix + ' ' + kind + r' END \*/)', re.S)
    if len(marker.findall(out)) != 1:
        raise SystemExit(f'Expected one {kind} marker pair')
    out = marker.sub(lambda m: m[1] + (root / 'src' / file).read_text(encoding='utf-8').rstrip() + m[2], out)
if args.check:
    if out != text:
        raise SystemExit('Embedded v2 assets are stale; run python3 scripts/bundle_v2.py')
else:
    p.write_text(out, encoding='utf-8')
