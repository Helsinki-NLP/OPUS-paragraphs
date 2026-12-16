One document per talk (`ted2020-<id>.xml`). The TED2020 data are transcript *lines* (subtitle-like translation units) with the same line number in all languages; OPUS split them into sentences, giving sentence ids `<line>` or `<line>.<n>`, and lines with several sentences are wrapped in `<p id="p<line>">`.

## Citation

@inproceedings{reimers-gurevych-2020-making,
  title = {Making Monolingual Sentence Embeddings Multilingual using Knowledge Distillation},
  author = {Reimers, Nils and Gurevych, Iryna},
  booktitle = {Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing (EMNLP)},
  year = {2020},
  pages = {4512--4525},
}
