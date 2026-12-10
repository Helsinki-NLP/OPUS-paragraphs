# opensubs_segments.py: paragraph-level segments from OPUS OpenSubtitles

The tool groups the sentence alignments of the OpenSubtitles devtest benchmark (or of the OPUS training data) into longer aligned segments. Subtitle timing decides where segments break. It needs only the Python 3 standard library.

## Usage

```bash
# test set, reading the password-protected devtest-raw zips directly
python3 opensubs_segments.py devtest-xml/test/de-et.xml.gz \
    -z de.zip -z et.zip --password <password> \
    -o de-et.test.jsonl

# Moses-style plain text (de-et.de, de-et.et, de-et.ids)
python3 opensubs_segments.py devtest-xml/test/de-et.xml.gz -z de.zip -z et.zip \
    --password <password> -f moses -o out/de-et

# training data: unpacked OPUS xml tree (.xml or .xml.gz), 16 workers
python3 opensubs_segments.py OpenSubtitles/xml/de-fi.xml.gz -d OpenSubtitles/xml \
    -j 16 -o de-fi.train.jsonl.gz
```

Documents are found by the `fromDoc` / `toDoc` paths in the alignment file. They can come from a directory (`-d`, with or without `.gz`) or from zip files (`-z`), matched by the last four path parts (`lang/year/movie/file.xml`). That way the devtest-raw zips (`OpenSubtitles/raw/xx/...`) and the OPUS release zips both work. Raw and tokenized (`<w>`) XML are both supported.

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

One segment per line, with these fields: `src_doc`, `trg_doc`, `seg`, `links`, `src_ids`, `trg_ids`, `start`, `end`, `size`, `n_links`, `gap_before`, `gap_after`, `max_internal_gap`, `holes` (unaligned sentences skipped inside the segment), and `src_sents` / `trg_sents` (sentence lists). Filters: `--skip-holes`, `--drop-short N`, `--min-doc-score`.

`src_text` / `trg_text` hold the same sentences joined with a newline character.

`tsv` writes `src<TAB>trg<TAB>src_doc<TAB>trg_doc<TAB>links`. `moses` writes `PREFIX.<src>`, `PREFIX.<trg>` and `PREFIX.ids`. Sentences in a segment are joined with `--sent-sep`. The default is the literal two-character string `\n`, so each segment stays on one line.

## Notes

* The devtest alignment files have no closing `</cesAlign>`. The parser accepts that.
* Streaming: only one linkGrp and its two documents are in memory at a time. `-j N` processes document pairs in parallel and keeps the output order.
* Python's zipfile decrypts ZipCrypto slowly. For large runs, unzip once and use `-d`.
