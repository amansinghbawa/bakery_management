#!/bin/sh
# Runs the test suite, lint, and the migration check, and stores the output.
# Usage: scripts/test_report.sh <name>   ->   test-results/<name>.log
set -u
name="${1:?usage: scripts/test_report.sh <name>}"
out="test-results/$name.log"
mkdir -p test-results
{
    echo "# Test report: $name"
    echo "branch: $(git branch --show-current)"
    echo "commit: $(git rev-parse --short HEAD) (code under test)"
    echo "date:   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "python: $(python --version 2>&1)"
    echo
    echo "## python manage.py test --settings=config.settings.test -v 2"
    python manage.py test --settings=config.settings.test -v 2 2>&1
    echo "exit: $?"
    echo
    echo "## ruff check ."
    ruff check . 2>&1
    echo "exit: $?"
    echo
    echo "## python manage.py makemigrations --check --dry-run"
    python manage.py makemigrations --check --dry-run --settings=config.settings.test 2>&1
    echo "exit: $?"
} > "$out" 2>&1
grep -E "^(Ran |OK|FAILED|exit: )" "$out"
