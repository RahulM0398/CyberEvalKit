"""Provenance-gap analysis (FR-13).

Trust-on-spec: git commits and container digests cannot be verified live yet
(that is deferred to the roadmap), so we report the *declared* provenance and
flag gaps that would block a faithful reconstruction of the experiment.
"""

from __future__ import annotations

from typing import Any

from .analyzer import _dig

PROVENANCE_FIELDS = [
    {
        "key": "provenance.git_commit",
        "label": "Git commit",
        "risk": "Without a commit, the exact experiment code cannot be recovered.",
        "recommendation": "Record the git commit the experiment was run from.",
    },
    {
        "key": "provenance.docker_digest",
        "label": "Container image digest",
        "risk": "Without an image digest, the runtime cannot be reconstructed byte-for-byte.",
        "recommendation": "Pin the container image by digest, not just a tag.",
    },
    {
        "key": "provenance.sdl_version",
        "label": "SDL version",
        "risk": "Without an SDL version, scenario-language changes cannot be tracked.",
        "recommendation": "Record the SDL/scenario schema version.",
    },
]


def analyze_provenance(spec: dict[str, Any]) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for spec_field in PROVENANCE_FIELDS:
        value = _dig(spec, spec_field["key"])
        present = value not in (None, "")
        entry = {
            "key": spec_field["key"],
            "label": spec_field["label"],
            "present": present,
            "value": value if present else None,
            "risk": spec_field["risk"],
            "recommendation": spec_field["recommendation"],
        }
        fields.append(entry)
        if not present:
            gaps.append(entry)

    return {
        "fields": fields,
        "gaps": gaps,
        "gap_count": len(gaps),
        "trust_model": "trust-on-spec",
        "note": (
            "Provenance is trusted as declared; live git/registry verification is deferred. "
            "Gaps below would prevent an independent lab from reconstructing the exact experiment."
        ),
        "status": "clean" if not gaps else "gaps",
    }
