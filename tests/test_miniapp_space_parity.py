"""The Mini App edge-space set must match Python ``str.isspace()`` (WISHENKA-349)."""

import json
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(30)

_SOURCE = Path(__file__).resolve().parents[1] / "wishenka/web/static/miniapp.js"

# Loads the shipped script from stdin and probes its real stripEdgeSpaces with every
# code point on both edges. The stubs only let the script's top level run.
_NODE_HARNESS = r"""
const fs = require('node:fs');
const vm = require('node:vm');

const context = vm.createContext({
  window: {},
  document: {getElementById: () => null, createElement: () => ({}), head: {append() {}}},
  setTimeout: () => 0,
});
vm.runInContext(fs.readFileSync(0, 'utf8'), context, {filename: 'miniapp.js', timeout: 5000});
if (typeof context.stripEdgeSpaces !== 'function') {
  throw new Error('stripEdgeSpaces is not a function in miniapp.js');
}

const stripped = [];
const partial = [];
for (let code = 0; code <= 0x10FFFF; code += 1) {
  const edge = String.fromCodePoint(code);
  const input = edge + 'a' + edge;
  const result = context.stripEdgeSpaces(input);
  if (result === 'a') stripped.push(code);
  else if (result !== input) partial.push(code);
}
process.stdout.write(JSON.stringify({stripped, partial}));
"""


def _describe(codes: set[int]) -> str:
    """Return the sorted code points with their Unicode names, or ``none``."""
    return (
        ", ".join(
            f"U+{code:04X} {unicodedata.name(chr(code), '<unnamed>')}" for code in sorted(codes)
        )
        or "none"
    )


def _mini_app_edge_spaces(source: str) -> set[int]:
    """Return the code points the given Mini App source strips from text edges."""
    node = shutil.which("node")
    assert node, "node is required for this check and was not found on PATH"
    process = subprocess.run(
        [node, "-e", _NODE_HARNESS],
        input=source,
        capture_output=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    assert process.returncode == 0, f"cannot read the Mini App set:\n{process.stderr}"
    probe = json.loads(process.stdout)
    partial = set(probe["partial"])
    assert not partial, f"stripped on one edge only: {_describe(partial)}"
    return set(probe["stripped"])


def _assert_edge_space_parity(source: str) -> None:
    """Fail unless the source strips exactly the ``str.isspace()`` code points."""
    mini_app = _mini_app_edge_spaces(source)
    assert mini_app, "Mini App edge-space set is empty"
    python = {code for code in range(sys.maxunicode + 1) if chr(code).isspace()}
    assert mini_app == python, (
        "Mini App edge spaces differ from str.isspace() "
        f"(Python {sys.version.split()[0]}, Unicode {unicodedata.unidata_version})\n"
        f"only in the Mini App: {_describe(mini_app - python)}\n"
        f"only in Python: {_describe(python - mini_app)}\n"
        "Fix PYTHON_SPACES in wishenka/web/static/miniapp.js; str.isspace() is the reference."
    )


def test_miniapp_edge_spaces_match_str_isspace() -> None:
    _assert_edge_space_parity(_SOURCE.read_text(encoding="utf-8"))
