#!/bin/bash
# Commit anything new under data/ and push, retrying if another run pushed first.
set -e
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add data
if git diff --cached --quiet; then echo "no new data"; exit 0; fi
git commit -q -m "data($1): $(date -u +%Y-%m-%dT%H:%MZ)"
for i in 1 2 3 4 5; do
  if git pull -q --rebase && git push -q; then echo "pushed"; exit 0; fi
  sleep $((RANDOM % 10 + 5))
done
echo "push failed after 5 tries"; exit 1
