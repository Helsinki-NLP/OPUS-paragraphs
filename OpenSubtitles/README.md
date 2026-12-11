# opensubs_segments.py: paragraph-level segments from OPUS OpenSubtitles

The tool groups the sentence alignments of the OpenSubtitles devtest benchmark (or of the OPUS training data) into longer aligned segments. Subtitle timing decides where segments break. It needs only the Python 3 standard library.

## Makefile workflow: paragraph-level OpenSubtitles2024 dev and test sets

```bash
cd OpenSubtitles
echo '<password>' > .zip-password   # password from the OpenSubtitles-devtest README
make all                            # test set: all 2,030 language pairs
make SET=dev all                    # development set (large, see below)
make hf-card                        # dataset card for all sets built so far
make hf-upload                      # gated upload to Helsinki-NLP/OpenSubtitles2024-paragraphs-devtest
```

`.zip-password` is ignored by git. You can also `export OPUS_ZIP_PASSWORD=...` instead; the password is never passed on a command line.

Output goes to `OpenSubtitles2024-paragraphs-devtest/`. That directory is what is uploaded:

* `test/xx-yy.jsonl.gz` and `dev/xx-yy.jsonl.gz`
* `stats.test.tsv` and `stats.dev.tsv`, with docs, segments and sentences per pair
* `README.md`, the dataset card: one config per language pair, with `test` and `validation` splits

**Test set** (`SET=test`, the default):

* `make all` sparse-clones only `devtest-xml/test` of the OpenSubtitles-devtest repository.
* `fetch_docs.py` downloads only the subtitle files named in the alignments, into `work/xml/`. It uses HTTP range requests on the per-language zips, so it fetches about 8,000 documents instead of 13 GB.

**Development set** (`SET=dev`):

* The dev alignments are not in the git repository. For each test pair, `make` downloads the full alignment file (`devtest-xml/xx-yy.xml.gz` on object storage, 6 GB in total). `split_devtest.py` then keeps every document pair that is not in the test set, which is the same rule upstream uses for the sentence-level dev sets.
* Because the dev set needs most subtitle files, the language zips (about 13 GB) are downloaded to `work/zips/`. The documents are then extracted in parallel (`JOBS`).
* The dev set is roughly 50 to 100 times the size of the test set. `DEV_MAX_DOCS=N` keeps only the N best-aligned document pairs per language pair, and `LANGPAIRS="ca-sk de-fi"` restricts the run to some pairs.

**Moses-style plain text** is written by `make moses` (or `make SET=dev moses`) to `OpenSubtitles2024-paragraphs-devtest-moses/<set>/xx-yy/<set>.{xx,yy,ids}`. It is not part of the HF release.

**Upload:** `make hf-upload` needs `pip install huggingface_hub` and `hf auth login`. It creates the dataset repo and sets it to gated (`HF_GATED=auto|manual`) before uploading anything. It uploads only the pairs listed in the stats files.

## Training data from OPUS OpenSubtitles v2024 (`SET=train`)

```bash
make SET=train list-pairs                      # language pairs + alignment size (MB)
make SET=train LANGPAIRS="af-bg de-fi" all     # convert some pairs
make SET=train TRAIN_FETCH=zip LANGPAIRS="en-fi" all
```

* The sentence alignments come from `https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2024/xml/xx-yy.xml.gz`. Use OPUS pair names, which are in alphabetical order (`de-fi`, not `fi-de`). The subtitles are the untokenized `raw/xx.zip` files. These are not encrypted, so no password is needed.
* With `TRAIN_FETCH=range` (the default), only the documents a pair needs are fetched with HTTP range requests, into `work/train-xml/`. This is good for small and medium pairs: af-bg (110 documents) takes about 1 min.
* With `TRAIN_FETCH=zip`, the full raw zips are downloaded to `work/train-zips/` and read directly. This is better for large pairs or many pairs with the same languages. Some zips are big: en is 36 GB and ar is 9 GB.
* Output goes to `OpenSubtitles2024-paragraphs-train/train/xx-yy.jsonl.gz`, and `stats.train.tsv` covers every pair converted so far. `make SET=train LANGPAIRS=... moses` writes plain text. Segmentation runs with `-j JOBS` within each pair. `OPUS_RELEASE` selects another release.

Other variables: `EXCLUDE_LANGS` (default `en_ze zh_ze`, the English and Chinese halves of bilingual subtitles), `SEGMENT_OPTS='--unaligned inside --min-size 60'` to change the segmentation, `JOBS`, `OUTDIR`, `WORKDIR` and `HF_REPO`.

## Usage of opensubs_segments.py

```bash
# a single language pair, with the password-protected devtest-raw zips
python3 opensubs_segments.py devtest-xml/test/de-et.xml.gz \
    -z de.zip -z et.zip --password-file .zip-password -o de-et.test.jsonl

# Moses-style plain text (out/de-et.de, out/de-et.et, out/de-et.ids)
python3 opensubs_segments.py devtest-xml/test/de-et.xml.gz -d work/xml -f moses -o out/de-et

# training data: unpacked OPUS xml tree (.xml or .xml.gz), 16 workers
python3 opensubs_segments.py OpenSubtitles/xml/de-fi.xml.gz -d OpenSubtitles/xml \
    -j 16 -o de-fi.train.jsonl.gz
```

## How segments are chosen

The units are the alignment links. 1:0 and 0:1 links are dropped by default; `--keep-empty` keeps them. Dynamic programming picks, for each movie, the set of boundaries between consecutive links that scores best. The score works like this:

* **Pause:** the gap is the time between the end of the subtitle block before the boundary and the start of the next block, taking the smaller value of source and target. A boundary scores `min(gap, --gap-cap) - min_gap`, so pauses longer than `min_gap` are worth breaking at.
* **`min_gap` threshold:** by default (`--min-gap auto`) this is set per document as the 75th percentile of all its pauses (`--gap-percentile`), and never less than 1.0 s (`--min-gap-floor`). Subtitle files differ a lot in how long text stays on screen: in the test sets, the 75th percentile ranges from 1.1 s to 3.2 s. A fixed number, such as `--min-gap 1.5`, also works. The value used is written to each record's `min_gap` field.
* **Inside a block:** a boundary that falls inside a subtitle block on either side (for example `-Yes. -No.`) gets `--inside-penalty`.
* **Unaligned sentences:** a boundary where unaligned sentences are skipped gets `--hole-bonus`, so holes in the text fall between segments, not inside them.
* **Size:** size is counted in whitespace tokens on the longer side; for zh, ja and th it is counted in characters / 1.5. `--size-unit chars|links` changes the unit. `--max-size` is a hard limit, apart from a single link that is too long on its own. Going below `--min-size` costs `--small-penalty`, scaled by how far below it is.
* **Unaligned sentences:** `--unaligned drop|inside|all` (default `drop`). `drop` keeps only aligned sentences, as in the sentence-level test sets. `inside` adds unaligned sentences that lie between the first and last aligned sentence of a segment. `all` also puts the ones between segments into the segment closer in time, so the whole document is covered. Added sentence ids are listed in `src_unaligned` / `trg_unaligned`.
* **Scene breaks:** a pause of at least `--hard-break` seconds (30 s) always splits.

Defaults: `--min-size 40 --max-size 500` tokens.

## Output (jsonl)

One segment per line, with these fields: `src_lang`, `trg_lang`, `src_doc`, `trg_doc`, `seg`, `links`, `src_ids`, `trg_ids`, `start`, `end`, `size`, `n_links`, `gap_before`, `gap_after`, `max_internal_gap`, `holes` (unaligned sentences skipped inside the segment), and `src_sents` / `trg_sents` (sentence lists). Filters: `--skip-holes`, `--drop-short N`, `--min-doc-score`.

`src_text` / `trg_text` hold the same sentences joined with a newline character.

`tsv` writes `src<TAB>trg<TAB>src_doc<TAB>trg_doc<TAB>links`. `moses` writes `PREFIX.<src>`, `PREFIX.<trg>` and `PREFIX.ids`. Sentences in a segment are joined with `--sent-sep`. The default is the literal two-character string `\n`, so each segment stays on one line.

## Notes

* The devtest alignment files have no closing `</cesAlign>`. The parser accepts that.
* Streaming: only one linkGrp and its two documents are in memory at a time. `-j N` processes document pairs in parallel and keeps the output order.
* Python's zipfile decrypts ZipCrypto slowly. For large runs, unzip once and use `-d`.
