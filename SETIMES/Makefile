# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS SETIMES (v2)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=bg-en all
#   make all

CORPUS       := SETIMES
OPUS_RELEASE ?= v2
UNIT         ?= group
GROUP_NAME   ?= article

## markup
PARA_OPTS    ?= --para-tag none --chapter-tag none --group-tag article --group-key id --para-from-id '(.+)'
SEGMENT_OPTS ?= --same-group

## articles are restored by setimes_articles.py (rule below)
FETCH        := articles

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk

## one document per pair and language, split into <article> elements
SPLIT := ${PYTHON} $(dir $(abspath $(firstword $(MAKEFILE_LIST))))setimes_articles.py

${DOCDIR}/.done.%: ${ALIGNDIR}/%.xml.gz \
		$${ZIPDIR}/$$(word 1,$$(subst -, ,$$*)).zip $${ZIPDIR}/$$(word 2,$$(subst -, ,$$*)).zip
	@mkdir -p ${DOCDIR} ${WORKDIR}/logs
	${SPLIT} $< $(foreach z,$(wordlist 2,3,$^),-z $z) -o ${DOCDIR} 2> ${WORKDIR}/logs/articles.$*.log
	touch $@
