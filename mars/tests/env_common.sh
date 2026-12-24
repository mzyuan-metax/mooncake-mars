#!/usr/bin/env bash
# Shared environment for mooncake-mars functional tests (mars/tests/).
# Sourced by run_all.sh and individual test launchers.
#
# Injects: dependency-prefix library path, HPCC path, air-gapped offline
# guards, and the isolated verification venv interpreter.
#
# Overrides:
#   MOONCAKE_VENV   verification venv (default: $HOME/venv-mooncake)
#   MC_DEPS_PREFIX  dependency prefix lib dir (default: $HOME/mooncake-deps/usr/lib)

set -u

_TESTS_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

export MOONCAKE_VENV=${MOONCAKE_VENV:-$HOME/venv-mooncake}
export MC_DEPS_PREFIX=${MC_DEPS_PREFIX:-$HOME/mooncake-deps/usr/lib}

# Dependency prefix libraries (glog/jsoncpp/ibverbs/numa/...) must be on the
# loader path for mooncake.engine (engine.so) to load.
export LD_LIBRARY_PATH="$MC_DEPS_PREFIX${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

# Mars HTHPCC runtime path (GPU memory semantics route; host-side TCP tests
# do not require a GPU, but the env is injected for uniformity).
export HPCC_PATH=${HPCC_PATH:-/opt/hpcc}

# Air-gapped guards: never reach for the network during tests.
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export MOONCAKE_TEST_OFFLINE=1

# Quieter engine logging during tests (override for debugging).
export MC_LOG_LEVEL=${MC_LOG_LEVEL:-ERROR}

PY="$MOONCAKE_VENV/bin/python"

if [ ! -x "$PY" ]; then
    echo "ERROR: verification venv python not found: $PY" >&2
    echo "Set MOONCAKE_VENV to a venv with mooncake-transfer-engine installed." >&2
    exit 1
fi
