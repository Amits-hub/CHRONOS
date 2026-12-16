#!/usr/bin/env bash
# spike/01_overview.sh — Repo-level facts: commits per title, date ranges, file counts.
# Usage: bash spike/01_overview.sh
# Run from CHRONOS root. Read-only.
set -uo pipefail
REPO="${REPO:-corpus_ecfr}"
cd "$REPO" || exit 1

T1="ecfr/title-01-General-Provisions"
T17="ecfr/title-17-Commodity-Securities-Exchanges"
T34="ecfr/title-34-Education"

echo "### Clone properties"
echo "partial clone filter : $(git config --get remote.origin.partialclonefilter || echo none)"
echo "promisor remote      : $(git config --get remote.origin.promisor || echo no)"
echo "shallow              : $([ -f .git/shallow ] && echo YES || echo no)"
echo "total commits        : $(git rev-list --count HEAD)"
echo "distinct author dates: $(git log --format='%ad' --date=short | sort -u | tr '\n' ' ')"
echo

echo "### Commit-message release dates (the real version timestamps)"
git log --format='%s' | sed -n 's/^release: //p' | sort > /tmp/all_rel.txt
echo "count with 'release:' subject : $(wc -l < /tmp/all_rel.txt)"
echo "earliest : $(head -1 /tmp/all_rel.txt)"
echo "latest   : $(tail -1 /tmp/all_rel.txt)"
echo "distinct : $(sort -u /tmp/all_rel.txt | wc -l)"
echo "per-year commit counts:"
cut -d- -f1 /tmp/all_rel.txt | uniq -c
echo

echo "### Per-title commit counts and release-date ranges"
printf '%-8s %-9s %-12s %-12s %-9s\n' TITLE COMMITS FIRST_REL LAST_REL FILES_HEAD
for pair in "01:$T1" "17:$T17" "34:$T34"; do
  num="${pair%%:*}"; path="${pair#*:}"
  git log --format='%H %s' -- "$path" > /tmp/t_$num.txt
  c=$(wc -l < /tmp/t_$num.txt)
  sed -n 's/^[0-9a-f]* release: //p' /tmp/t_$num.txt | sort > /tmp/t_${num}_d.txt
  first=$(head -1 /tmp/t_${num}_d.txt); last=$(tail -1 /tmp/t_${num}_d.txt)
  files=$(git ls-tree -r --name-only HEAD -- "$path" | grep -c '\.md$')
  printf '%-8s %-9s %-12s %-12s %-9s\n' "$num" "$c" "${first:-none}" "${last:-none}" "$files"
done
echo

echo "### All titles present in git history (working tree is sparse; history is not)"
git ls-tree --name-only HEAD ecfr/ | wc -l | sed 's/^/titles in HEAD tree: /'
git log --format=%H | while read -r s; do git ls-tree --name-only "$s" ecfr/ 2>/dev/null; done \
  | sort -u | wc -l | sed 's/^/distinct title dir names across all history: /'
echo

echo "### .md file counts at HEAD, per title, per depth pattern"
for pair in "01:$T1" "17:$T17" "34:$T34"; do
  num="${pair%%:*}"; path="${pair#*:}"
  echo "-- title $num --"
  git ls-tree -r --name-only HEAD -- "$path" | grep '\.md$' \
    | awk -F/ '{print NF" path segments"}' | sort | uniq -c | sort -rn
  echo "   non-.md files under title: $(git ls-tree -r --name-only HEAD -- "$path" | grep -vc '\.md$')"
  echo "   basename patterns:"
  git ls-tree -r --name-only HEAD -- "$path" | grep '\.md$' | xargs -n1 basename 2>/dev/null \
    | sed 's/[0-9]\+/N/g; s/\.md$//' | sed 's/\..*//' | sort | uniq -c | sort -rn | head -5
done
