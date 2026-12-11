#!/usr/bin/env python3
"""
hf_dataset.py -- statistics, dataset card and Hugging Face upload for the
paragraph-level OpenSubtitles release directory produced by the Makefile.

  hf_dataset.py stats  OUTDIR/<set>/*.jsonl.gz > OUTDIR/stats.<set>.tsv
  hf_dataset.py card   OUTDIR --repo ORG/NAME > OUTDIR/README.md
  hf_dataset.py upload OUTDIR --repo ORG/NAME [--gated auto|manual]

stats and card only need the standard library; upload needs huggingface_hub
(pip install huggingface_hub) and a login (hf auth login, or HF_TOKEN).
"""

import argparse
import glob
import gzip
import json
import os
import statistics
import sys


def pair_stats(path):
    docs = set()
    n = ss = ts = 0
    sizes = []
    src_lang = trg_lang = None
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            src_lang, trg_lang = r.get("src_lang"), r.get("trg_lang")
            docs.add(r["src_doc"])
            n += 1
            ss += len(r["src_sents"])
            ts += len(r["trg_sents"])
            sizes.append(r["size"])
    pair = os.path.basename(path)[:-len(".jsonl.gz")]
    if src_lang is None:
        src_lang, _, trg_lang = pair.partition("-")
    return {
        "pair": pair, "src": src_lang, "trg": trg_lang, "docs": len(docs),
        "segments": n, "src_sents": ss, "trg_sents": ts,
        "median_size": statistics.median(sizes) if sizes else 0,
    }


COLS = ["pair", "src", "trg", "docs", "segments", "src_sents", "trg_sents", "median_size"]


SPLITS = [("test", "test"), ("dev", "validation")]   # (set dir, HF split)


def read_stats(outdir, setname):
    """Rows of OUTDIR/stats.<set>.tsv, or None if there is no such file."""
    path = os.path.join(outdir, "stats.%s.tsv" % setname)
    if not os.path.exists(path):
        return None
    rows = []
    with open(path, encoding="utf-8") as f:
        header = f.readline().rstrip("\n").split("\t")
        for line in f:
            rows.append(dict(zip(header, line.rstrip("\n").split("\t"))))
    return [r for r in rows if int(r["segments"]) > 0]


def all_stats(outdir):
    stats = {}
    for setname, _ in SPLITS:
        rows = read_stats(outdir, setname)
        if rows is not None:
            stats[setname] = rows
    if not stats:
        sys.exit("no stats.<set>.tsv in %s (run make stats)" % outdir)
    return stats


def cmd_stats(opts):
    print("\t".join(COLS))
    for path in sorted(opts.files):
        st = pair_stats(path)
        print("\t".join(str(st[c]) for c in COLS))


CARD_BODY = """
# {pretty_name}

Paragraph-level version of the OpenSubtitles2024 test and development sets
([OpenSubtitles-devtest](https://github.com/Helsinki-NLP/OpenSubtitles-devtest)).
The sentence alignments of each movie / series episode are grouped into longer
aligned segments ("paragraphs"), so that translation can be evaluated with
context beyond a single sentence. Segment boundaries are placed at pauses in
the subtitle timing (scene and dialogue breaks), with sizes of roughly 40 to
500 tokens.

{split_table}

The test split contains the best-aligned subtitle pairs (at most 5 per
language pair) of the sentence-level OpenSubtitles2024 test sets; the
validation split contains the remaining aligned subtitle pairs of the
held-out 2024 data, the same as the sentence-level development sets.
Bilingual Chinese-English subtitles (`en_ze`, `zh_ze`) are not included.

**Access is gated** to keep the data out of web-crawled training corpora.
Please do not redistribute it in plain text and do not use it for training.

## Usage

```python
from datasets import load_dataset
ds = load_dataset("{repo}", "de-fi", split="test")   # or split="validation"
print(ds[0]["src_text"])
```

Every language pair is a configuration named `xx-yy`; the files are
`test/xx-yy.jsonl.gz` and `dev/xx-yy.jsonl.gz`. `stats.test.tsv` and
`stats.dev.tsv` list documents, segments and sentences per language pair.

## Fields

| field | description |
|---|---|
| `src_lang`, `trg_lang` | language codes |
| `src_doc`, `trg_doc` | subtitle documents (OPUS paths) |
| `seg` | segment number within the document pair |
| `src_text`, `trg_text` | segment text, sentences separated by newlines |
| `src_sents`, `trg_sents` | the sentences of the segment |
| `src_ids`, `trg_ids` | sentence ids in the subtitle XML |
| `links` | ids of the sentence alignment links in the segment |
| `start`, `end` | time span of the segment in the source subtitles |
| `size` | size in tokens (longer side) |
| `n_links` | number of sentence alignment links |
| `gap_before`, `gap_after` | pause (seconds) before / after the segment, if timed |
| `max_internal_gap` | longest pause inside the segment |
| `holes` | unaligned sentences skipped inside the segment |
| `min_gap` | pause threshold used for this document |
| `doc_score` | alignment score of the document pair |

## How it was made

`opensubs_segments.py` from [OPUS-paragraphs](https://github.com/Helsinki-NLP/OPUS-paragraphs)
groups the sentence alignment links of each document pair with dynamic programming.
A boundary is preferred where both subtitle tracks pause for longer than the
75th percentile of the pauses in that movie. A boundary inside a subtitle block
is penalised, and boundaries at unaligned sentences get a bonus. Pauses of 30
seconds or more always split a segment. Unaligned sentences are not included.

## Citation

```bibtex
@inproceedings{{tiedemann-etal-2026-opensubtitles2024,
  title = {{OpenSubtitles2024: A Massively Parallel Dataset of Movie Subtitles for MT Development and Evaluation}},
  author = {{Tiedemann, Joerg and Luo, Hengyu}},
  booktitle = {{Proceedings of the Fifteenth Language Resources and Evaluation Conference (LREC 2026)}},
  year = {{2026}},
  pages = {{8897--8907}},
  publisher = {{European Language Resources Association (ELRA)}},
  doi = {{10.63317/4ivg578ub2ob}},
}}
```

Please also acknowledge [opensubtitles.org](https://www.opensubtitles.org).
"""

GATE_PROMPT = ("This paragraph-level dataset is gated to keep it out of "
               "web-crawled training data. By requesting access you agree not "
               "to redistribute it in plain text and not to use it for training "
               "machine translation or language models.")


def size_category(n):
    for lim, name in ((1000, "n<1K"), (10000, "1K<n<10K"), (100000, "10K<n<100K"),
                      (1000000, "100K<n<1M"), (10000000, "1M<n<10M"),
                      (100000000, "10M<n<100M")):
        if n < lim:
            return name
    return "100M<n<1B"


def cmd_card(opts):
    stats = all_stats(opts.outdir)
    rows = [r for rs in stats.values() for r in rs]
    langs = sorted({r["src"] for r in rows} | {r["trg"] for r in rows})
    base = sorted({l.split("_")[0] for l in langs})
    nsegs = sum(int(r["segments"]) for r in rows)
    y = ["---", "pretty_name: %s" % json.dumps(opts.pretty_name),
         "task_categories:", "- translation", "multilinguality:", "- translation",
         "size_categories:", "- %s" % size_category(nsegs), "language:"]
    y += ["- %s" % l for l in base]
    y += ["extra_gated_prompt: >-", "  " + GATE_PROMPT,
          "extra_gated_fields:",
          "  I agree not to redistribute this data in plain text: checkbox",
          "  I agree not to use this data for training: checkbox",
          "configs:"]
    pairs = sorted({r["pair"] for r in rows})
    have = {s: {r["pair"] for r in rs} for s, rs in stats.items()}
    for pair in pairs:
        y += ["- config_name: %s" % pair, "  data_files:"]
        for setname, split in SPLITS:
            if pair in have.get(setname, ()):
                y += ["  - split: %s" % split,
                      "    path: %s/%s.jsonl.gz" % (setname, pair)]
    y.append("---")
    table = ["| split | language pairs | languages | documents | segments | source sentences |",
             "|---|---:|---:|---:|---:|---:|"]
    for setname, split in SPLITS:
        rs = stats.get(setname)
        if not rs:
            continue
        ls = {r["src"] for r in rs} | {r["trg"] for r in rs}
        table.append("| %s | %d | %d | %s | %s | %s |" % (
            split, len(rs), len(ls),
            "{:,}".format(sum(int(r["docs"]) for r in rs)),
            "{:,}".format(sum(int(r["segments"]) for r in rs)),
            "{:,}".format(sum(int(r["src_sents"]) for r in rs))))
    body = CARD_BODY.format(pretty_name=opts.pretty_name, repo=opts.repo or "ORG/NAME",
                            split_table="\n".join(table))
    sys.stdout.write("\n".join(y) + "\n" + body)


def cmd_upload(opts):
    stats = all_stats(opts.outdir)
    from huggingface_hub import HfApi
    api = HfApi()
    api.create_repo(opts.repo, repo_type="dataset", exist_ok=True,
                    private=opts.private or None)
    # gate the repository BEFORE any data is uploaded
    if opts.gated != "none":
        api.update_repo_settings(opts.repo, repo_type="dataset", gated=opts.gated)
    # upload only the pairs listed in the stats files (skips stale/excluded pairs)
    allow = ["README.md"]
    for setname, rows in stats.items():
        allow.append("stats.%s.tsv" % setname)
        allow += ["%s/%s.jsonl.gz" % (setname, r["pair"]) for r in rows]
    ignore = ["*.log", "*.tmp.gz"]
    if hasattr(api, "upload_large_folder"):   # resumable (huggingface_hub < 2)
        api.upload_large_folder(repo_id=opts.repo, repo_type="dataset",
                                folder_path=opts.outdir, allow_patterns=allow,
                                ignore_patterns=ignore)
    else:
        api.upload_folder(repo_id=opts.repo, repo_type="dataset",
                          folder_path=opts.outdir, allow_patterns=allow,
                          ignore_patterns=ignore,
                          commit_message="paragraph-level OpenSubtitles2024 dev/test sets")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stats")
    s.add_argument("files", nargs="+", help="jsonl.gz files of the release")
    c = sub.add_parser("card")
    c.add_argument("outdir")
    c.add_argument("--repo", default=os.environ.get("HF_REPO"))
    c.add_argument("--pretty-name", default="OpenSubtitles2024 paragraph-level dev and test sets")
    u = sub.add_parser("upload")
    u.add_argument("outdir")
    u.add_argument("--repo", required=True)
    u.add_argument("--gated", choices=["auto", "manual", "none"], default="auto")
    u.add_argument("--private", action="store_true")
    opts = p.parse_args(argv)
    {"stats": cmd_stats, "card": cmd_card, "upload": cmd_upload}[opts.cmd](opts)


if __name__ == "__main__":
    main()
