"""Portability drift analysis (FR-14 / PRD 5.6).

Compares the first two declared portability environments field-by-field
(OS, kernel, sensor versions, rule packs, container image/digest) and surfaces
material divergences as explicit reproducibility risks.
"""

from __future__ import annotations

from typing import Any

from .analyzer import _dig
from .load import load_structured, safe_resolve

COMPARE_FIELDS = [
    ("os", "Operating system"),
    ("kernel", "Kernel version"),
    ("container_image", "Container image"),
    ("container_digest", "Container image digest"),
    ("sensor_versions", "Sensor versions"),
    ("rule_packs", "Detection rule packs"),
]


def _load_environment(entry: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    result = {"name": entry.get("name", "?"), "spec_ref": entry.get("spec"), "data": {}, "error": None}
    ref = entry.get("spec")
    if not ref:
        result["error"] = "no environment spec path declared"
        return result
    try:
        resolved = safe_resolve(ref, base_dir)
        if not resolved.exists():
            result["error"] = f"environment spec '{ref}' not found"
            return result
        result["data"] = load_structured(resolved)
    except Exception as exc:  # noqa: BLE001 - surface any load error as a drift note
        result["error"] = str(exc)
    return result


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return sorted(_normalize(v) for v in value)
    return value


def _risk_for(field_key: str, matched: bool) -> str:
    if matched:
        return "Identical across environments -- no portability risk from this field."
    risks = {
        "os": "Different operating systems can change syscall behavior and detection efficacy.",
        "kernel": "Kernel differences alter eBPF/audit telemetry and can shift detection outcomes.",
        "container_image": "Different base images may ship different tool and library versions.",
        "container_digest": "A different image digest means the runtime is not byte-identical.",
        "sensor_versions": "Sensor version drift changes what telemetry is emitted and how.",
        "rule_packs": "Different detection rule packs directly change what gets detected.",
    }
    return risks.get(field_key, "This field differs between environments and may affect reproducibility.")


def compare_environments(spec: dict[str, Any], base_dir: str | None = None) -> dict[str, Any]:
    base_dir = base_dir or _dig(spec, "_meta.spec_dir")
    environments = _dig(spec, "portability.environments") or []

    if len(environments) < 2:
        return {
            "available": False,
            "environments": [e.get("name", "?") if isinstance(e, dict) else str(e) for e in environments],
            "fields": [],
            "differences": 0,
            "interpretation": (
                "Fewer than two portability environments are declared, so drift cannot be assessed. "
                "Declare at least two target environments to measure portability."
            ),
        }

    env_a = _load_environment(environments[0], base_dir)
    env_b = _load_environment(environments[1], base_dir)

    load_errors = [e["error"] for e in (env_a, env_b) if e["error"]]

    fields: list[dict[str, Any]] = []
    differences = 0
    for key, label in COMPARE_FIELDS:
        value_a = env_a["data"].get(key)
        value_b = env_b["data"].get(key)
        matched = _normalize(value_a) == _normalize(value_b) and value_a is not None
        if not matched:
            differences += 1
        fields.append(
            {
                "field": key,
                "label": label,
                "env_a": value_a,
                "env_b": value_b,
                "match": matched,
                "risk": _risk_for(key, matched),
            }
        )

    if load_errors:
        interpretation = (
            "One or more environment specs could not be loaded: "
            + "; ".join(load_errors)
            + ". Portability comparison is incomplete."
        )
    elif differences == 0:
        interpretation = (
            f"Environments '{env_a['name']}' and '{env_b['name']}' are identical across all compared "
            "fields -- results should port cleanly."
        )
    else:
        interpretation = (
            f"Environments '{env_a['name']}' and '{env_b['name']}' differ in {differences} field(s). "
            "Each divergence is a portability risk that can change detection outcomes across labs."
        )

    return {
        "available": True,
        "environments": [env_a["name"], env_b["name"]],
        "env_a": env_a,
        "env_b": env_b,
        "fields": fields,
        "differences": differences,
        "load_errors": load_errors,
        "interpretation": interpretation,
    }
