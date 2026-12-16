#!/usr/bin/env bash
# spike/05_renames.sh -- census of path renames in git history for titles 1/17/34.
# Distinguishes "section number changed" (a real renumber) from "only the
# directory changed" (a part/subpart heading edit or a subjectgroup regrouping).
# Usage: bash spike/05_renames.sh          (writes spike/out/renames.tsv)
set -uo pipefail
REPO="${REPO:-corpus_ecfr}"
OUT="$(pwd)/spike/out"; mkdir -p "$OUT"
cd "$REPO" || exit 1

PATHS="ecfr/title-01-General-Provisions ecfr/title-17-Commodity-Securities-Exchanges ecfr/title-34-Education"

# commit<TAB>reldate<TAB>similarity<TAB>oldpath<TAB>newpath
git log --diff-filter=R --name-status -M --find-renames=50% \
        --format='@@@%H %s' -- $PATHS 2>/dev/null \
| awk -F'\t' '
  /^@@@/ { sha=substr($0,4,40); rel=$0; sub(/^@@@[0-9a-f]+ release: /,"",rel); next }
  /^R/   { print sha "\t" rel "\t" $1 "\t" $2 "\t" $3 }
' > "$OUT/renames.tsv"

echo "total rename records: $(wc -l < "$OUT/renames.tsv")"
echo "commits containing renames: $(cut -f1 "$OUT/renames.tsv" | sort -u | wc -l)"
echo
echo "### similarity index distribution"
cut -f3 "$OUT/renames.tsv" | sort | uniq -c | sort -rn | head -12
echo
echo "### per title"
for t in title-01-General-Provisions title-17-Commodity-Securities-Exchanges title-34-Education; do
  n=$(grep -c "ecfr/$t/" "$OUT/renames.tsv" || true)
  echo "  $t : $n rename records"
done
echo
echo "### did the SECTION FILENAME change, or only its directory?"
awk -F'\t' '{
  no=$4; nn=$5
  sub(/.*\//,"",no); sub(/.*\//,"",nn)
  if (no==nn) same++; else { diff++; if (dn<25) { print "  FILENAME CHANGED: " no "  ->  " nn > "/dev/stderr"; dn++ } }
} END {
  print "  same filename, directory moved : " same+0
  print "  filename itself changed        : " diff+0
}' "$OUT/renames.tsv"
echo
echo "### what part of the directory changed (first differing segment)"
awk -F'\t' '{
  n=split($4,A,"/"); m=split($5,B,"/")
  for(i=1;i<=(n<m?n:m);i++) if(A[i]!=B[i]) { seg=B[i]; sub(/-.*/,"",seg); print seg; break }
}' "$OUT/renames.tsv" | sort | uniq -c | sort -rn
echo
echo "wrote $OUT/renames.tsv"
