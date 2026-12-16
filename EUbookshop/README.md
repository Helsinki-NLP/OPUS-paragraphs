# EUbookshop: aligned paragraphs from OPUS EUbookshop

Paragraph-level (document-level) parallel data from [OPUS EUbookshop](https://opus.nlpl.eu/EUbookshop/corpus/version/EUbookshop) v2: 48 languages, 794 language pairs; **no English** (see below). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd EUbookshop
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-fr all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=doc LANGPAIRS=de-fr all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-fr all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/EUbookshop-paragraphs
```

* Default unit: `UNIT=paragraph` (one segment per aligned paragraph group). Output: `EUbookshop-paragraphs/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag p --group-tag none --chapter-tag none`
* `SEGMENT_OPTS`: `--detokenize`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `xml/xx.zip` of `https://object.pouta.csc.fi/OPUS-EUbookshop/v2/`, downloaded to `work/v2/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

Publications of the EU Bookshop, converted from PDF, one document per publication (`<id>/<id>.xml`). **Exception: this pipeline uses the tokenized OPUS XML (`xml/xx.zip`)**, because the raw zips of EUbookshop v2 are empty (1.3 KB, only README and LICENSE). The tokenized XML has paragraphs `<p id="...">`, sentences `s<p>.<n>` and words `<w>` with POS tags and lemmas:

```xml
<html><body><p id="4">
<s lang="de" id="s4.1">
 <w hun="NN" tree="NN" lem="Situation" id="w4.1.1">Situation</w>
 <w hun="ART" tree="ART" lem="die" id="w4.1.2">der</w>
 ...
```

The words are joined with spaces and detokenized with the Moses detokenizer (`--detokenize`, needs `pip install sacremoses`; set `SEGMENT_OPTS=` to keep the tokenized text). The detokenized text is close to, but not the same as, the original. `xml/en.zip` is **empty (0 bytes)** in the release, so all pairs with English are excluded (`EXCLUDE_PAIRS`). The zips are large (de 3.3 GB, fr 3.9 GB, it 2.3 GB); `FETCH=docs` fetches only the documents of the pairs (and `MAX_DOCS=N` a sample).

## Results

de-fr, sample of the first 300 document pairs (298 with links): 251,290 paragraph segments (87% 1:1), median 39 tokens, 57% single sentences; `UNIT=doc`: 132,112 segments, median 68 tokens. EUbookshop documents are long (up to 3,000 kept paragraphs per publication).

Caveats:

* The alignment files of EUbookshop v2 are not well-formed: most `<linkGrp>` elements have no end tag (de-fr: 14,980 linkGrps, 3,270 end tags). `opus_paragraphs.py` takes a new `<linkGrp>` as the end of the open one.
* The PDF conversion and the sentence alignment are noisy: there are segments that are not translations of each other (e.g. in the debates of the European Parliament, `AXAA*`), and some links point to sentence ids that are not in the documents (17,656 in the sample). Filtering (e.g. with sentence embeddings) is recommended.

## Files

* `Makefile`: settings for EUbookshop, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
