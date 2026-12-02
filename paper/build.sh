#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
python3 -B analyze_paper.py
latexmk -xelatex -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build main.tex
