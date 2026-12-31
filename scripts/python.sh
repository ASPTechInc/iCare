#!/bin/sh
# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

# Runs Python from the project's virtual environment (.venv) when there is one and the
# system Python otherwise. The npm scripts and git hooks use it, so they work without
# activating the environment first.
#
# e.g. sh scripts/python.sh manage.py test

cd "$(dirname "$0")/.." || exit 1

for python in .venv/bin/python .venv/Scripts/python.exe; do
    [ -x "$python" ] && exec "$python" "$@"
done
exec python3 "$@"
