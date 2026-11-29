#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Never mutate an existing environment implicitly. Upgrades use a new
# extracted application directory; a valid existing install is reusable.
if [ -e .venv ] || [ -L .venv ]; then
    if [ ! -f .venv/.lab-install-complete ] || [ ! -x .venv/bin/python ]; then
        echo "Existing unverified .venv retained. Use a new application directory." >&2
        exit 1
    fi
    .venv/bin/python scripts/verify_install.py
    exit $?
fi
"${LAB_INSTALL_PYTHON:-python3}" -m venv .venv
.venv/bin/python scripts/install_locked.py
.venv/bin/python scripts/verify_install.py --record
