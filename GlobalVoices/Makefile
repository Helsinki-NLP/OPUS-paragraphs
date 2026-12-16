# -*-makefile-*-
#
# Aligned paragraph-level data from OPUS GlobalVoices (v2018q4)
# See README.md; the workflow is in ../common/opus-paragraphs.mk:
#
#   make list-pairs
#   make LANGPAIRS=de-en all
#   make all

CORPUS       := GlobalVoices
OPUS_RELEASE ?= v2018q4
UNIT         ?= paragraph

## markup
PARA_OPTS    ?= --para-tag P,TITLE --group-tag none --chapter-tag none
SEGMENT_OPTS ?= 

include $(dir $(abspath $(lastword $(MAKEFILE_LIST))))../common/opus-paragraphs.mk
