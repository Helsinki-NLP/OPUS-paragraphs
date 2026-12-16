# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS News-Commentary (v16)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := News-Commentary
OPUS_RELEASE ?= v16
UNIT         ?= paragraph

## markup
PARA_OPTS    ?= --para-tag p,HEADLINE --group-tag none --chapter-tag none
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
