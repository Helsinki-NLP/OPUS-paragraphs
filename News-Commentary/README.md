# News-Commentary: aligned paragraphs from OPUS News-Commentary

Paragraph-level (document-level) parallel data from [OPUS News-Commentary](https://opus.nlpl.eu/News-Commentary/corpus/version/News-Commentary) v16: 15 languages, 109 language pairs (zips up to 50 MB). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd News-Commentary
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=doc LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/News-Commentary-paragraphs
```

* Default unit: `UNIT=paragraph` (one segment per aligned paragraph group). Output: `News-Commentary-paragraphs/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag p,HEADLINE --group-tag none --chapter-tag none`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-News-Commentary/v16/`, downloaded to `work/v16/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

Commentaries from Project Syndicate, one document per article (`<slug>.xml`, the same name in all languages), with a `<HEADLINE>` and paragraphs `<p id="...">`:

```xml
<document>
  <HEADLINE><s id="1">Es ist zu einfach, dem Islam die Schuld zu geben</s></HEADLINE>
  <p id="1">
    <s id="2">Durch die Terroranschläge in Amerika ...</s>
    <s id="3">...</s>
```

Paragraphs are `<p>` and `<HEADLINE>`. The paragraphs are real multi-sentence paragraphs, so the paragraph unit already gives document-level segments; `UNIT=doc` joins them up to 500 tokens.

## Results

de-en: 9,259 document pairs (some are empty or have no links and are skipped), 111,181 paragraph segments (99% 1:1), median 63 tokens, 12% single sentences; `UNIT=doc`: 18,578 segments, median 432 tokens.

## Files

* `Makefile`: settings for News-Commentary, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
