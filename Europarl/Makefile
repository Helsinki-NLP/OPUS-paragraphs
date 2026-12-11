# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS Europarl
#
#   make list-pairs                    language pairs in the OPUS release (+ size in MB)
#   make all                           all language pairs: download, convert (jsonl), stats
#   make LANGPAIRS="de-en fi-sv" all   some language pairs (OPUS order: de-en, not en-de)
#   make UNIT=speaker all              join paragraphs of a speaker turn (up to MAX_SIZE tokens)
#   make moses                         Moses-style plain text (not part of the HF release)
#   make hf-card                       Hugging Face dataset card (${OUTDIR}/README.md)
#   make hf-upload                     upload ${OUTDIR} to HF_REPO
#
# The pipeline is generic for OPUS corpora with paragraph markup in the raw XML:
# CORPUS, OPUS_RELEASE and the markup options in PARA_OPTS select another one.

SHELL   := /bin/bash
PYTHON  ?= python3
JOBS    ?= 4

CORPUS       ?= Europarl
OPUS_RELEASE ?= v8
OPUS_URL     ?= https://object.pouta.csc.fi/OPUS-${CORPUS}/${OPUS_RELEASE}

## paragraph: one segment per aligned paragraph (group)
## speaker:   consecutive aligned paragraphs of one speaker turn, up to MAX_SIZE
UNIT     ?= paragraph
MAX_SIZE ?= 500

## markup of the documents (Europarl: <CHAPTER>, <SPEAKER ID=...>, <P>)
PARA_OPTS ?= --para-tag P --group-tag SPEAKER --chapter-tag CHAPTER --group-key ID
## further options for opus_paragraphs.py; --same-speaker drops paragraph groups
## that mix speaker turns (in Europarl almost always sentence alignment errors)
SEGMENT_OPTS ?= --same-speaker

SET      := train
RELEASE  ?= ${CORPUS}-${UNIT}s
WORKDIR  ?= work
OUTDIR   ?= ${RELEASE}
MOSESDIR ?= ${RELEASE}-moses

## Hugging Face upload (not gated: this is training data)
HF_REPO  ?= Helsinki-NLP/${RELEASE}
HF_GATED ?= none

THIS_MAKEFILE := $(abspath $(lastword ${MAKEFILE_LIST}))
SCRIPTDIR := $(dir ${THIS_MAKEFILE})
EXTRACT   := ${PYTHON} ${SCRIPTDIR}opus_paragraphs.py
HFDATA    := ${PYTHON} ${SCRIPTDIR}hf_dataset.py

ALIGNDIR  := ${WORKDIR}/${OPUS_RELEASE}/xml
ZIPDIR    := ${WORKDIR}/${OPUS_RELEASE}/raw
PAIRLIST  := ${WORKDIR}/${OPUS_RELEASE}/pairs.txt

## language pairs: LANGPAIRS or all pairs of the release (listed on first use)
ifeq (${LANGPAIRS},)
  PAIRS = $(shell test -s ${PAIRLIST} || \
		(mkdir -p $(dir ${PAIRLIST}) && \
		 ${PYTHON} ${SCRIPTDIR}list_opus_pairs.py ${OPUS_URL} | cut -f1 > ${PAIRLIST}); \
		cat ${PAIRLIST})
else
  PAIRS = ${LANGPAIRS}
endif

LANGS  = $(sort $(subst -, ,${PAIRS}))
JSONL  = $(patsubst %,${OUTDIR}/${SET}/%.jsonl.gz,${PAIRS})
MOSES  = $(patsubst %,${MOSESDIR}/${SET}/%/${SET}.ids,${PAIRS})

EXTRACT_OPTS = --unit ${UNIT} --max-size ${MAX_SIZE} ${PARA_OPTS} -j ${JOBS} ${SEGMENT_OPTS}

.PHONY: all list-pairs data alignments zips jsonl convert moses stats hf-card hf-upload \
	clean clean-all

all: jsonl
	${MAKE} -f ${THIS_MAKEFILE} stats

list-pairs:
	@${PYTHON} ${SCRIPTDIR}list_opus_pairs.py ${OPUS_URL}

data: alignments zips
alignments: $(patsubst %,${ALIGNDIR}/%.xml.gz,${PAIRS})
zips: $(patsubst %,${ZIPDIR}/%.zip,${LANGS})

## sentence alignments and untokenized documents (raw) from OPUS
${ALIGNDIR}/%.xml.gz:
	mkdir -p $(dir $@)
	curl -sSf -o $@.part ${OPUS_URL}/xml/$*.xml.gz
	mv $@.part $@

${ZIPDIR}/%.zip:
	mkdir -p $(dir $@)
	curl -sSf -C - -o $@.part ${OPUS_URL}/raw/$*.zip
	mv $@.part $@

.SECONDARY:

convert: jsonl
jsonl: ${JSONL}
moses: ${MOSES}

## the zips of a pair: $(word 1/2) of the pair split at '-'
.SECONDEXPANSION:
${OUTDIR}/${SET}/%.jsonl.gz: ${ALIGNDIR}/%.xml.gz \
		$${ZIPDIR}/$$(word 1,$$(subst -, ,$$*)).zip $${ZIPDIR}/$$(word 2,$$(subst -, ,$$*)).zip
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${EXTRACT} $< $(foreach z,$(wordlist 2,3,$^),-z $z) ${EXTRACT_OPTS} \
		-f jsonl -o $@.tmp.gz 2> ${WORKDIR}/logs/${UNIT}.$*.jsonl.log
	mv $@.tmp.gz $@

${MOSESDIR}/${SET}/%/${SET}.ids: ${ALIGNDIR}/%.xml.gz \
		$${ZIPDIR}/$$(word 1,$$(subst -, ,$$*)).zip $${ZIPDIR}/$$(word 2,$$(subst -, ,$$*)).zip
	@mkdir -p $(dir $@) ${WORKDIR}/logs
	${EXTRACT} $< $(foreach z,$(wordlist 2,3,$^),-z $z) ${EXTRACT_OPTS} \
		-f moses -o $(dir $@)${SET} 2> ${WORKDIR}/logs/${UNIT}.$*.moses.log
	touch $@

## statistics over all pairs converted so far
stats: ${OUTDIR}/stats.${SET}.tsv

${OUTDIR}/stats.${SET}.tsv: $(wildcard ${OUTDIR}/${SET}/*.jsonl.gz)
	${HFDATA} stats $^ > $@

hf-card:
	${HFDATA} card ${OUTDIR} --repo ${HF_REPO} --corpus ${CORPUS} \
		--release ${OPUS_RELEASE} --unit ${UNIT} > ${OUTDIR}/README.md

## needs: pip install huggingface_hub, and `hf auth login` (or HF_TOKEN)
hf-upload: hf-card
	${HFDATA} upload ${OUTDIR} --repo ${HF_REPO} --gated ${HF_GATED}

clean:
	rm -rf ${OUTDIR} ${MOSESDIR}

clean-all: clean
	rm -rf ${WORKDIR}
