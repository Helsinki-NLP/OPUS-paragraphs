# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS EMEA (v3)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := EMEA
OPUS_RELEASE ?= v3
UNIT         ?= doc

## markup
PARA_OPTS    ?= --para-tag none --group-tag none --chapter-tag none --para-from-id '^s?(\d+)\.'
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
