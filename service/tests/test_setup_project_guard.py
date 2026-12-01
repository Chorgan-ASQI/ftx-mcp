"""Source-level pins: SetupProject never fabricates undeclared web-engine variables.

Studio 1.8.0.555 closed on ``Execute SetupProject``. ``EnsureWebEngineCore`` called
``GetOrCreateVariable`` through unguarded ``SetIfPresent`` / ``SetArrayIfPresent``
helpers, the same orphan-variable access violation ``DeclaredPropertyGuard``
documents. No dotnet here, so these pin the C# source; the bench ``build_check``
remains the compile gate.
"""
from __future__ import annotations

import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[2] / "studio-bridge" / "StudioMCPBridge.cs"


def _src() -> str:
    return BRIDGE.read_text(encoding="utf-8")


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    depth, i = 0, src.index("{", start)
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[i : j + 1]
    raise AssertionError(f"unterminated body for {signature}")


def test_web_engine_setters_only_materialize_through_safe_materialize() -> None:
    src = _src()
    for sig in ("private bool SetIfPresent(", "private bool SetArrayIfPresent("):
        body = _body(src, sig)
        assert "GetOrCreateVariable" not in body, f"{sig} must go through SafeMaterialize"
        assert "SafeMaterialize(" in body


def test_safe_materialize_requires_a_ua_type_declaration() -> None:
    body = _body(_src(), "private static IUAVariable SafeMaterialize(")
    assert "IsNodeAttributeName(name)" in body
    assert "cur.SuperType" in body and "cur.GetVariable(name) != null" in body
    # the only GetOrCreateVariable sits behind the type-chain check
    assert body.count("GetOrCreateVariable") == 1
    assert body.index("cur.GetVariable(name) != null") < body.index("GetOrCreateVariable")


def test_scalar_setter_refuses_array_typed_properties() -> None:
    body = _body(_src(), "private bool SetIfPresent(")
    assert "DeclaredArrayGuard(node, name)" in body


def test_ensure_web_engine_reports_skipped_properties() -> None:
    body = _body(_src(), "private string EnsureWebEngineCore(")
    assert "var skipped = new List<string>();" in body
    assert '\\"skipped\\":[' in body
    for call in re.findall(r"Set(?:Array)?IfPresent\(eng,[^;]*\)", body):
        assert call.rstrip(")").endswith("skipped"), call
