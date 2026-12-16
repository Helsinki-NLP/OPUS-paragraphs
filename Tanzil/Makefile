# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS Tanzil (v1)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := Tanzil
OPUS_RELEASE ?= v1
UNIT         ?= group
GROUP_NAME   ?= sura

## markup
PARA_OPTS    ?= --para-tag none --group-tag none --chapter-tag none --para-from-id '^s?(\d+\.\d+)' --group-from-id '^s?(\d+)\.'
SEGMENT_OPTS ?= --same-group --unique-docs

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
