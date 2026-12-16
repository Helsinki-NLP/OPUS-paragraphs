# EMEA: aligned paragraphs from OPUS EMEA

Paragraph-level (document-level) parallel data from [OPUS EMEA](https://opus.nlpl.eu/EMEA/corpus/version/EMEA) v3: 22 languages, 231 language pairs (zips about 30 MB per language). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd EMEA
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/EMEA-chunks
```

* Default unit: `UNIT=doc` (consecutive aligned paragraphs of a document, up to `MAX_SIZE` tokens). Output: `EMEA-chunks/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag none --group-tag none --chapter-tag none --para-from-id '^s?(\d+)\.'`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-EMEA/v3/`, downloaded to `work/v3/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

Documents of the European Medicines Agency (EPARs, product information), converted from PDF. There is no paragraph markup, but the sentence ids `s<block>.<n>` keep the text blocks of the PDF conversion:

```xml
<letsmt version="1.0"><head></head><body>
<s id="s18.1">Der Jahresbericht 2000 wird dem Verwaltungsrat gemäß Artikel 55 Absatz 3 der Verordnung (EWG) Nr.</s>
<s id="s18.2">2309/93 des Rates durch den Direktor der EMEA vorgelegt und ...</s>
<s id="s19.1">Vorherige Jahresberichte und andere Dokumente sind ...</s>
```

The pipeline takes these blocks as paragraphs (`--para-from-id '^s?(\d+)\.'`). Many blocks are headings, table cells and list items, so most paragraphs are short; `UNIT=doc` joins consecutive aligned blocks into longer segments.

## Results

de-en: 1,939 documents. Paragraph unit: 668,751 segments (96% 1:1 blocks), median 8 tokens, 62% single sentences. `UNIT=doc`: 68,197 segments, median 94 tokens (chunks end where the PDF blocks of the two languages do not match).

## Files

* `Makefile`: settings for EMEA, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
