#!/usr/bin/env bash
# Run every test_*.py file under custom_components/buspro/tests with the
# PYTHONPATH each file actually needs (repo root, for
# `custom_components.buspro....` imports, plus custom_components/buspro
# itself, for the local `tests.bootstrap`/`pybuspro....` imports).
#
# Usage: scripts/run_tests.sh [substring-filter]
#   scripts/run_tests.sh            # run every test file
#   scripts/run_tests.sh dimmer     # only files whose path contains "dimmer"
set -uo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root" || exit 1

filter="${1:-}"
export PYTHONPATH="$repo_root:$repo_root/custom_components/buspro"

mapfile -t files < <(find custom_components/buspro/tests -name "test_*.py" | sort)
if [[ -n "$filter" ]]; then
    mapfile -t files < <(printf '%s\n' "${files[@]}" | grep -- "$filter")
fi

fail=0
total=${#files[@]}
for f in "${files[@]}"; do
    out="$(python3 "$f" 2>&1)"
    if [[ $? -ne 0 ]]; then
        echo "FAIL: $f"
        echo "$out" | tail -20 | sed 's/^/    /'
        fail=$((fail + 1))
    fi
done

ok=$((total - fail))
echo "----"
echo "$ok/$total test files passed"
[[ $fail -eq 0 ]]
