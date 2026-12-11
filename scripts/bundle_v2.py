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
for kind, file in [('CSS', 'workspace-v2.css'), ('JS', 'workspace-v2.js')]:
    marker = re.compile(r'(\/\* Q2 ' + kind + r' START \*\/\n).*?(\n\/\* Q2 ' + kind + r' END \*\/)', re.S)
    if len(marker.findall(out)) != 1:
        raise SystemExit(f'Expected one {kind} marker pair')
    out = marker.sub(lambda m: m[1] + (root / 'src' / file).read_text(encoding='utf-8').rstrip() + m[2], out)
if args.check:
    if out != text:
        raise SystemExit('Embedded v2 assets are stale; run python3 scripts/bundle_v2.py')
else:
    p.write_text(out, encoding='utf-8')
