#!/usr/bin/env python3
"""
hf_dataset.py -- statistics, dataset card and Hugging Face upload for a
paragraph-level release directory produced by the Makefile
(OUTDIR/train/xx-yy.jsonl.gz).

  hf_dataset.py stats  OUTDIR/train/*.jsonl.gz > OUTDIR/stats.train.tsv
  hf_dataset.py card   OUTDIR --repo ORG/NAME --corpus TED2020 --release v1 \
                       --unit doc --about card.md > OUTDIR/README.md
  hf_dataset.py upload OUTDIR --repo ORG/NAME

stats and card only need the standard library; upload needs huggingface_hub
(pip install huggingface_hub) and a login (hf auth login, or HF_TOKEN).
"""

import argparse
import gzip
import json
import os
import statistics
import sys

COLS = ["pair", "src", "trg", "docs", "segments", "src_sents", "trg_sents",
        "src_tokens", "trg_tokens", "median_size"]
SPLITS = [("train", "train")]   # (set dir, HF split)


def pair_stats(path):
    docs = set()
    n = ss = ts = stok = ttok = 0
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
            stok += len(r["src_text"].split())
            ttok += len(r["trg_text"].split())
            sizes.append(r["size"])
    pair = os.path.basename(path)[:-len(".jsonl.gz")]
    if src_lang is None:
        src_lang, _, trg_lang = pair.partition("-")
    return {"pair": pair, "src": src_lang, "trg": trg_lang, "docs": len(docs),
            "segments": n, "src_sents": ss, "trg_sents": ts,
            "src_tokens": stok, "trg_tokens": ttok,
            "median_size": statistics.median(sizes) if sizes else 0}


def cmd_stats(opts):
    print("\t".join(COLS))
    for path in sorted(opts.files):
        st = pair_stats(path)
        print("\t".join(str(st[c]) for c in COLS))


def read_stats(outdir, setname):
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


CARD_BODY = """
# {pretty_name}

Paragraph-level parallel data from [OPUS](https://opus.nlpl.eu) {corpus}
({release}), made from the untokenized OPUS documents and the OPUS sentence
alignment. {unit_text}

{about}

{split_table}

## Usage

```python
from datasets import load_dataset
ds = load_dataset("{repo}", "{example_pair}", split="train")
print(ds[0]["src_text"])
```

Every language pair is a configuration named `xx-yy` (OPUS order); the files
are `train/xx-yy.jsonl.gz`. `stats.train.tsv` lists documents, segments,
sentences and tokens per language pair.

## Fields

| field | description |
|---|---|
| `src_lang`, `trg_lang` | language codes |
| `src_doc`, `trg_doc` | documents (OPUS paths) |
| `seg` | segment number within the document pair |
| `chapter` | chapter or section id, where the documents have one |
| `align` | number of source and target paragraphs, e.g. `1-1` |
| `n_beads` | number of minimal aligned paragraph groups in the segment |
| `src_paras`, `trg_paras` | paragraph ids |
| `src_para_lens`, `trg_para_lens` | sentences per paragraph |
| `src_group`, `trg_group` | attributes of the enclosing group element (speaker turn, article, sura), `null` if there is none |
| `same_group` | one group with the same id on both sides |
| `links` | sentence alignment links (`xtargets`) |
| `n_links` | number of sentence alignment links |
| `src_ids`, `trg_ids` | sentence ids in the documents |
| `size` | size in whitespace tokens (longer side) |
| `src_sents`, `trg_sents` | the sentences of the segment |
| `src_text`, `trg_text` | segment text, sentences separated by newlines |

## How it was made

`opus_paragraphs.py` from [OPUS-paragraphs](https://github.com/Helsinki-NLP/OPUS-paragraphs)
connects the paragraphs of the two documents through the sentence links. Each
connected group of paragraphs is kept if all its sentences are aligned, its
paragraphs are consecutive on both sides and it does not cross another group.
Groups longer than {max_size} tokens are left out.

## Citation

Please cite OPUS and the original corpus:

```bibtex
@inproceedings{{tiedemann-2012-parallel,
  title = {{Parallel Data, Tools and Interfaces in {{OPUS}}}},
  author = {{Tiedemann, J{{\\"o}}rg}},
  booktitle = {{Proceedings of the Eighth International Conference on Language Resources and Evaluation (LREC'12)}},
  year = {{2012}},
  pages = {{2214--2218}},
}}
{citation}
```
"""

UNIT_TEXT = {
    "paragraph": "Every segment is one aligned paragraph group (almost always one "
                 "paragraph on each side).",
    "group": "Consecutive aligned paragraphs of the same {group_name} are joined "
             "into segments of at most {max_size} tokens.",
    "doc": "Consecutive aligned paragraphs of a document are joined into "
           "segments of at most {max_size} tokens.",
}


def read_about(path):
    """Corpus description file: markdown, then a line '## Citation' and the
    BibTeX entries of the corpus (without code fences)."""
    if not path:
        return "", ""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    about, _, cite = text.partition("## Citation")
    return about.strip(), cite.strip()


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
    nsegs = sum(int(r["segments"]) for r in rows)
    pretty = opts.pretty_name or "%s %s-level parallel data" % (opts.corpus, opts.unit)
    y = ["---", "pretty_name: %s" % json.dumps(pretty),
         "task_categories:", "- translation", "multilinguality:", "- translation",
         "size_categories:", "- %s" % size_category(nsegs), "language:"]
    y += ["- %s" % l for l in langs]
    y += ["configs:"]
    have = {s: {r["pair"] for r in rs} for s, rs in stats.items()}
    for pair in sorted({r["pair"] for r in rows}):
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
    about, citation = read_about(opts.about)
    pairs = sorted({r["pair"] for r in rows})
    example = "de-en" if "de-en" in pairs else pairs[0]
    unit_text = UNIT_TEXT.get(opts.unit, "").format(
        group_name=opts.group_name, max_size=opts.max_size)
    body = CARD_BODY.format(pretty_name=pretty, repo=opts.repo or "ORG/NAME",
                            corpus=opts.corpus, release=opts.release,
                            unit_text=unit_text, about=about,
                            citation=citation, example_pair=example,
                            max_size=opts.max_size,
                            split_table="\n".join(table))
    sys.stdout.write("\n".join(y) + "\n" + body)


def cmd_upload(opts):
    stats = all_stats(opts.outdir)
    from huggingface_hub import HfApi
    api = HfApi()
    api.create_repo(opts.repo, repo_type="dataset", exist_ok=True,
                    private=opts.private or None)
    if opts.gated != "none":
        api.update_repo_settings(opts.repo, repo_type="dataset", gated=opts.gated)
    allow = ["README.md"]
    for setname, rows in stats.items():
        allow.append("stats.%s.tsv" % setname)
        allow += ["%s/%s.jsonl.gz" % (setname, r["pair"]) for r in rows]
    ignore = ["*.log", "*.tmp.gz"]
    if hasattr(api, "upload_large_folder"):
        api.upload_large_folder(repo_id=opts.repo, repo_type="dataset",
                                folder_path=opts.outdir, allow_patterns=allow,
                                ignore_patterns=ignore)
    else:
        api.upload_folder(repo_id=opts.repo, repo_type="dataset",
                          folder_path=opts.outdir, allow_patterns=allow,
                          ignore_patterns=ignore,
                          commit_message="paragraph-level parallel data")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stats")
    s.add_argument("files", nargs="+", help="jsonl.gz files of the release")
    c = sub.add_parser("card")
    c.add_argument("outdir")
    c.add_argument("--repo", default=os.environ.get("HF_REPO"))
    c.add_argument("--corpus", required=True)
    c.add_argument("--release", required=True)
    c.add_argument("--unit", default="paragraph", choices=sorted(UNIT_TEXT))
    c.add_argument("--group-name", default="group",
                   help="what a group is (speaker turn, article, sura)")
    c.add_argument("--max-size", default="500")
    c.add_argument("--about", default=None,
                   help="markdown file with the corpus description and, after "
                        "a line '## Citation', its BibTeX")
    c.add_argument("--pretty-name", default=None)
    u = sub.add_parser("upload")
    u.add_argument("outdir")
    u.add_argument("--repo", required=True)
    u.add_argument("--gated", choices=["auto", "manual", "none"], default="none")
    u.add_argument("--private", action="store_true")
    opts = p.parse_args(argv)
    {"stats": cmd_stats, "card": cmd_card, "upload": cmd_upload}[opts.cmd](opts)


if __name__ == "__main__":
    main()
