# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS EUbookshop (v2)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-fr all
#   make all

CORPUS       := EUbookshop
OPUS_RELEASE ?= v2
UNIT         ?= paragraph

## markup
PARA_OPTS    ?= --para-tag p --group-tag none --chapter-tag none
SEGMENT_OPTS ?= --detokenize

## the raw zips of EUbookshop v2 are empty: use the tokenized XML (and detokenize)
DOC_FORMAT   ?= xml
## xml/en.zip is empty (0 bytes) in the release: no pairs with English
EXCLUDE_PAIRS ?= en-% %-en

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
