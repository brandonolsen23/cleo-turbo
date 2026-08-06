#!/bin/bash
# Regenerate the whole audit. Run from the project root.
set -e
cd "$(dirname "$0")/../.."
.venv/bin/python scripts/audit/introspect_db.py
.venv/bin/python scripts/audit/introspect_clean.py
.venv/bin/python scripts/audit/classify.py
.venv/bin/python scripts/audit/build_html.py
echo "done -> docs/audit/"
