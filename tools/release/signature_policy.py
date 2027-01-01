#!/usr/bin/env python3
"""Fail-closed guard for full-image builds that do not verify code signatures."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def inspect_source(source):
    """Return blockers; absence of known markers is not proof of a trusted verifier."""
    blockers = []
    if (
        "miniamfi_vnode_check_signature" in source
        and "*cs_flags |= CS_SIGNED;" in source
    ):
        blockers.append(
            "the AMFI stand-in marks code blobs CS_SIGNED without validating their signature"
        )
    if "AMFI_DYLD_OUTPUT_ALLOW_ALL" in source:
        blockers.append("the AMFI stand-in allows all dyld policy")
    if "AMFI_BOOTARG_STATE_NOT_ENFORCING" in source:
        blockers.append("the AMFI stand-in reports signature enforcement as disabled")
    if not blockers:
        blockers.append(
            "no reviewed, supported code-signature verifier is registered; manual security review is required"
        )
    return blockers


def blockers(root=ROOT):
    source_path = Path(root) / "xnu/files/bsd/kern/kern_minimac.c"
    try:
        source = source_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"cannot inspect code-signature policy source: {exc}"]
    return inspect_source(source)


def main():
    issues = blockers()
    for issue in issues:
        print(f"BLOCKED: {issue}", file=sys.stderr)
    print(
        "Full image packaging requires an independently reviewed, enforcing signature policy.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
