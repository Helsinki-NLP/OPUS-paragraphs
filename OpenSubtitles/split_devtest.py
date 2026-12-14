#!/usr/bin/env python3
"""
split_devtest.py -- derive the development set alignments from the full
OpenSubtitles-devtest alignment file of a language pair: all document pairs
(linkGrp elements) that are NOT in the test set alignment file.

  split_devtest.py FULL.xml.gz TEST.xml.gz [--max-docs N] | gzip > DEV.xml.gz

With --max-docs N only the N document pairs with the highest alignment score
are kept (ties keep file order). Works line by line on the XCES files as
written by OPUS (one element per line), so memory stays small apart from
--max-docs, which needs two passes.
"""

import argparse
import gzip
import re
import sys

GRP_RE = re.compile(r'<linkGrp\b[^>]*>')
ATTR_RE = re.compile(r'(\w+)="([^"]*)"')


def open_text(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def doc_pairs(path):
    pairs = set()
    with open_text(path) as f:
        for line in f:
            m = GRP_RE.search(line)
            if m:
                a = dict(ATTR_RE.findall(m.group(0)))
                pairs.add((a.get("fromDoc"), a.get("toDoc")))
    return pairs


def scored_groups(path, exclude):
    """(score, index) of all document pairs not excluded, in file order."""
    out = []
    with open_text(path) as f:
        for line in f:
            m = GRP_RE.search(line)
            if m:
                a = dict(ATTR_RE.findall(m.group(0)))
                if (a.get("fromDoc"), a.get("toDoc")) not in exclude:
                    out.append((float(a.get("score", 0)), len(out)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("full")
    p.add_argument("test")
    p.add_argument("--max-docs", type=int, default=0,
                   help="keep only the N best-scoring document pairs (0 = all)")
    opts = p.parse_args(argv)

    exclude = doc_pairs(opts.test)
    keep = None
    if opts.max_docs > 0:
        groups = scored_groups(opts.full, exclude)
        best = sorted(groups, key=lambda x: (-x[0], x[1]))[:opts.max_docs]
        keep = set(i for _, i in best)

    out = sys.stdout
    out.write('<?xml version="1.0" encoding="utf-8"?>\n'
              '<!DOCTYPE cesAlign PUBLIC "-//CES//DTD XML cesAlign//EN" "">\n'
              '<cesAlign version="1.0">\n')
    copying = False
    idx = -1
    with open_text(opts.full) as f:
        for line in f:
            m = GRP_RE.search(line)
            if m:
                a = dict(ATTR_RE.findall(m.group(0)))
                pair = (a.get("fromDoc"), a.get("toDoc"))
                if pair in exclude:
                    copying = False
                else:
                    idx += 1
                    copying = keep is None or idx in keep
                if copying:
                    out.write(line[m.start():])
                continue
            if copying:
                if "</linkGrp>" in line:
                    out.write(line[:line.index("</linkGrp>") + len("</linkGrp>")] + "\n")
                    copying = False
                else:
                    out.write(line)
    out.write("</cesAlign>\n")


if __name__ == "__main__":
    main()
