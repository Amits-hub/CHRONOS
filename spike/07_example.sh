#!/usr/bin/env bash
# spike/07_example.sh -- print the before/after of one renumbered section.
# Usage: bash spike/07_example.sh <sha> <oldpath> <newpath> [headlines]
set -uo pipefail
REPO="${REPO:-corpus_ecfr}"
cd "$REPO" || exit 1
SHA="$1"; OLD="$2"; NEW="$3"; N="${4:-14}"
PAR=$(git rev-parse "${SHA}^")
echo "commit      : $SHA"
echo "release     : $(git log -1 --format=%s "$SHA")"
echo "parent      : $PAR"
echo "OLD path    : $OLD"
echo "NEW path    : $NEW"
echo
echo "----- BEFORE ($PAR:$OLD) -----"
git show "$PAR:$OLD" | grep -n . | head -"$N"
echo
echo "----- AFTER ($SHA:$NEW) -----"
git show "$SHA:$NEW" | grep -n . | head -"$N"
echo
echo "----- unified diff (rename-aware) -----"
git diff -M --find-renames=40% "$PAR" "$SHA" -- "$OLD" "$NEW" | head -40
