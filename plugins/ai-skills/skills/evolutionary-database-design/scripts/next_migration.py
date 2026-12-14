#!/usr/bin/env python3
"""Allocate the next migration sequence number and detect clashes.

Usage:
    python next_migration.py <migrations_dir> [description]

Recognised filename styles (case-insensitive extension is ignored):
    0007_add_column.sql             plain zero-padded sequence
    V7__add_column.sql              Flyway versioned (V<n>__desc)
    20260909120000_add_column.rb    14-digit timestamp (Rails/Prisma style)

Prints the highest number found, any duplicate numbers, and the next
filename in the dominant style of the directory. Exit code 1 on duplicates
so it can gate CI. Exit code 2 on usage error.
"""

import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

PATTERNS = {
    "flyway": re.compile(r"^V(\d+)__(.+)\.[^.]+$", re.IGNORECASE),
    "timestamp": re.compile(r"^(\d{14})_(.+)\.[^.]+$"),
    "plain": re.compile(r"^(\d+)_(.+)\.[^.]+$"),
}


def classify(name):
    for style, pat in PATTERNS.items():
        m = pat.match(name)
        if m:
            return style, int(m.group(1)), len(m.group(1)), m.group(2)
    return None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    root = Path(argv[1])
    desc = argv[2] if len(argv) > 2 else "describe_change"
    desc = re.sub(r"[^A-Za-z0-9]+", "_", desc).strip("_").lower()
    if not root.is_dir():
        print(f"error: {root} is not a directory")
        return 2

    found = []
    for p in sorted(root.iterdir()):
        if p.is_file():
            c = classify(p.name)
            if c:
                found.append((p.name, *c))

    if not found:
        print(f"no migrations recognised in {root}")
        print(f"next: {root / ('0001_' + desc + '.sql')}")
        return 0

    styles = Counter(f[1] for f in found)
    style = styles.most_common(1)[0][0]
    by_num = defaultdict(list)
    for name, st, num, width, _ in found:
        if st == style:
            by_num[num].append(name)

    highest = max(by_num)
    width = max(f[3] for f in found if f[1] == style)
    dupes = {n: names for n, names in by_num.items() if len(names) > 1}

    print(f"directory : {root}")
    print(f"style     : {style} ({styles[style]} of {len(found)} files)")
    print(f"highest   : {highest}")

    if style == "timestamp":
        nxt = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        nxt_name = f"{nxt}_{desc}"
    elif style == "flyway":
        nxt_name = f"V{highest + 1}__{desc}"
    else:
        nxt_name = f"{highest + 1:0{width}d}_{desc}"

    ext = Path(found[0][0]).suffix
    print(f"next      : {root / (nxt_name + ext)}")

    if dupes:
        print("DUPLICATE sequence numbers (renumber yours, clean, re-migrate):")
        for n in sorted(dupes):
            for name in dupes[n]:
                print(f"  {n}: {name}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
