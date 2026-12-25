#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONFAULTHANDLER=1
export PYTHONPATH="${script_dir}/../src"
exec bash "$script_dir/with_gtk_display.sh" python3 "$script_dir/smoke_app.py"
