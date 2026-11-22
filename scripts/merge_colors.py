#!/usr/bin/env python3
"""Save CJ color lists to data/colors.json ({cj_id: [{"name", "image"}]}). build.py reads it to show
color buttons on product pages. data/products.json is not touched.

Usage:
  python3 scripts/merge_colors.py --ids             # print the CJ IDs to paste into scripts/cj_colors.js
  python3 scripts/merge_colors.py cj-colors.json    # save the file that scripts/cj_colors.js downloaded

Products CJ returned no colors for keep the type-a-color box. Re-running only adds or updates products
in the new file; colors already saved for other products stay.
Help: README.md > "Color buttons".
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCTS = json.load(open(os.path.join(ROOT, "data", "products.json")))
PATH = os.path.join(ROOT, "data", "colors.json")

if len(sys.argv) < 2:
    sys.exit(__doc__)
if sys.argv[1] == "--ids":
    print(json.dumps(sorted({p["cj_id"] for p in PRODUCTS if p.get("cj_id")})))
    sys.exit()

saved = json.load(open(PATH)) if os.path.exists(PATH) else {}
for cj_id, got in json.load(open(sys.argv[1])).items():
    cols = [{"name": n.strip()[:40], "image": im} for n, im in got.get("colors") or [] if n.strip()]
    if cols:
        saved[cj_id] = cols
with open(PATH, "w") as f:
    json.dump(dict(sorted(saved.items())), f, indent=1, ensure_ascii=False)
    f.write("\n")
have = sum(1 for p in PRODUCTS if p.get("cj_id") in saved)
print(f"Color buttons: {have} of {len(PRODUCTS)} products have colors.")
