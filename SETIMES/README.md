# SETIMES: aligned paragraphs from OPUS SETIMES (Southeast European Times)

Paragraph-level (document-level) parallel data from [OPUS SETIMES](https://opus.nlpl.eu/SETIMES/corpus/version/SETIMES) v2: 10 languages (bg, bs, el, en, hr, mk, ro, sq, sr, tr), 45 language pairs (zips about 100 MB per language). The pipeline uses the generic tools in [`../common`](../common/README.md) with the settings for the markup of this corpus.

## Makefile workflow

```bash
cd SETIMES
make list-pairs                   # language pairs of the release (+ alignment size in MB)
make LANGPAIRS=bg-en all          # one language pair (OPUS order)
make all                          # all language pairs
make moses                        # Moses-style plain text
make hf-card hf-upload            # dataset card and upload to Helsinki-NLP/SETIMES-articles
```

* Default unit: `UNIT=group` (consecutive aligned paragraphs of one article, up to `MAX_SIZE` tokens). Output: `SETIMES-articles/train/xx-yy.jsonl.gz` and `stats.train.tsv` (the name follows `UNIT`).
* Markup options (`PARA_OPTS`): `--para-tag none --chapter-tag none --group-tag article --group-key id --para-from-id '(.+)'`
* `SEGMENT_OPTS`: `--same-group`
* Data: sentence alignments `xml/xx-yy.xml.gz` and documents `raw/xx.zip` of `https://object.pouta.csc.fi/OPUS-SETIMES/v2/`, downloaded to `work/v2/`. The articles are restored by `setimes_articles.py` into `work/v2/docs/` (log in `work/logs/articles.xx-yy.log`).
* Logs with the counts of kept and dropped paragraph groups: `work/logs/<unit>.xx-yy.jsonl.log`.

## Document markup and how it is used

News articles of the Southeast European Times. OPUS has **one document per language pair and language** (`bg/setimes.bg-en.xml`), a flat sequence of `<s>` elements with all articles concatenated: no article boundaries, no paragraphs, and the sentence alignment is 1:1 throughout.

```xml
<letsmt version="1.0"><head></head><body>
<s id="1">Croatia's local elections head to second round</s>
<s id="2">Results showed a lack of outright victories in the first round, ...</s>
<s id="3">And election monitors reported violations of ...</s>
<s id="4">By Natasa Radic for Southeast European Times in Zagreb -- 21/05/09</s>
<s id="5">Croatians voted in local and regional elections Sunday (May 17th). [Getty Images]</s>
```

`setimes_articles.py` restores the articles first. Every article starts with a title (no final punctuation), one or two subtitle sentences and a byline or source line that ends with a date (`-- 21/05/09`, `(Euronews, SNA - 24/04/08)`), which is the same in all languages. Date lines are found on both sides, the title is the closest sentence without final punctuation in the 4 sentences before it, and a date line without such a title (`(Various sources – 21/07/08 - 28/07/08)` after news briefs) ends an article. Both documents are written again with `<article id="N">` around the sentences, with the same boundaries on both sides (mapped through the alignment) and unchanged sentence ids, to `work/v2/docs/`. Then every sentence is a "paragraph" and, with `UNIT=group` (the default) and `--same-group`, consecutive sentences of an article are joined into segments of up to 500 tokens.

## Results

bg-en: 213,160 sentences, 7,629 articles (8,416 date lines; 1,818 source lines at the end of news briefs), 13,380 segments, median 442 tokens (16 sentences). Boundaries are heuristic: an article whose title ends in `?` or `!` is joined to the previous one up to its byline.

## Files

* `Makefile`: settings for SETIMES, includes `../common/opus-paragraphs.mk`
* `card.md`: corpus description and citation for the Hugging Face dataset card
* `setimes_articles.py`: restores article boundaries (standard library only)
