# Tanzil: aligned paragraphs from OPUS Tanzil

Paragraph-level (document-level) parallel data from [OPUS Tanzil](https://opus.nlpl.eu/Tanzil/corpus/version/Tanzil) v1: 42 languages, 878 language pairs (zips up to 6 MB). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd Tanzil
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=de-en all          # one language pair (OPUS order)
make all                          # all language pairs
make UNIT=paragraph LANGPAIRS=de-en all  # another segment unit
make FETCH=docs MAX_DOCS=500 LANGPAIRS=de-en all   # sample: documents of the first 500 document pairs only
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/Tanzil-suras
```

* Default unit: `UNIT=group` (consecutive aligned paragraphs of one sura, up to `MAX_SIZE` tokens). Output: `Tanzil-suras/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag none --group-tag none --chapter-tag none --para-from-id '^s?(\d+\.\d+)' --group-from-id '^s?(\d+)\.'`
* `SEGMENT_OPTS`: `--same-group --unique-docs`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-Tanzil/v1/`, downloaded to `work/v1/`. `FETCH=docs` reads only the documents a pair needs from the remote zips (HTTP range requests) instead of downloading whole zips; this pays off for few pairs or samples of the big corpora.
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

Translations of the Quran, one document per translation (`de/khoury.xml`), several translations per language. Sentence ids are `s<sura>.<verse>`; verses with several sentences are `<p id="<sura>.<verse>">` with sentences `s<sura>.<verse>.<n>`:

```xml
<text>
 <s id="s2.6">Denen, die ungläubig sind, ist es gleich, ob du sie warnst ...</s>
 <p id="2.7">
  <s id="s2.7.0">Versiegelt hat Gott ihre Herzen und ihr Gehör, ...</s>
  <s id="s2.7.1">Und bestimmt ist für sie eine gewaltige Pein.</s>
 </p>
```

The pipeline takes verses as paragraphs (`--para-from-id`) and suras as groups (`--group-from-id`), and with `UNIT=group` (the default) joins consecutive aligned verses of a sura into segments of up to 500 tokens. The alignment has every translation of one language aligned to every translation of the other (de-en: 4 x 15 = 60 document pairs of the same text); `--unique-docs` uses each translation only once, so a pair gives as many document pairs as the smaller language has translations. Leave it out (`SEGMENT_OPTS=--same-group`) to get all combinations.

## Results

de-en (with --unique-docs): 4 document pairs, 1,679 segments, median 455 tokens (26 verses).

## Files

* `Makefile`: settings for Tanzil, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
