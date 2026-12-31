#!/bin/bash
# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

# Checks that every Python package iCare installs has a free and open source licence.
# Runs locally or in CI. Install requirement-dev.txt first.

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Part of a licence's name is enough to match (--partial-match).
# To accept another licence, check that it is on https://spdx.org/licenses/ as OSI approved
# or FSF libre, then add it here.
FOSS_LICENCES="MIT;BSD;Apache;Mozilla Public License;MPL-2.0;ISC;LGPL;GNU Lesser General Public License;Python Software Foundation;PSF-2.0"

sh scripts/python.sh -m piplicenses --from=mixed --partial-match --allow-only="$FOSS_LICENCES" --order=license

echo "FOSS audit passed: every installed package has an accepted licence."
