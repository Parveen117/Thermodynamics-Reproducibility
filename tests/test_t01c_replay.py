import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from verify_t01c_replay import load_json, verify_replay

REFERENCE = ROOT / "results/T01C_IAPWS95_CONTROL.json"


def test_bounded_replay_accepts_small_eos_and_residual_drift():
    ref = load_json(REFERENCE)
    obs = copy.deepcopy(ref)
    obs["control_points"][1]["raw_channels"]["K_T_MPa"] *= 1 + 8e-11
    obs["control_points"][0]["normalized_plucker_residual"] += 1e-17
    obs["control_points"][0]["plucker_residual"] *= -1
    assert verify_replay(ref, obs) > 100


@pytest.mark.parametrize("mutation", [
    lambda p: p["raw_channels"].__setitem__("K_T_MPa", p["raw_channels"]["K_T_MPa"] * 1.000001),
    lambda p: p["raw_channels"].__setitem__("cp_kJ_kgK", float("nan")),
    lambda p: p["raw_channels"].pop("K_T_MPa"),
    lambda p: p.__setitem__("temperature_K", p["temperature_K"] + 0.001),
    lambda p: p.__setitem__("status", "FAIL_CONTROL"),
    lambda p: p.__setitem__("normalized_plucker_residual", 1e-11),
    lambda p: p.__setitem__("flat_closure_error", 1e-9),
    lambda p: p.__setitem__("extra", 0),
    lambda p: p.__setitem__("flat_closure", True),
])
def test_replay_rejects_contract_and_material_drift(mutation):
    ref = load_json(REFERENCE)
    obs = copy.deepcopy(ref)
    mutation(obs["control_points"][0])
    with pytest.raises(ValueError):
        verify_replay(ref, obs)


def test_modified_reference_rejected_even_with_matching_replay():
    ref = load_json(REFERENCE)
    ref["control_points"][0]["pressure_MPa"] = 0.2
    with pytest.raises(ValueError, match="reference digest"):
        verify_replay(ref, copy.deepcopy(ref))


def test_duplicate_json_key_is_rejected(tmp_path):
    p = tmp_path / "dup.json"
    p.write_text('{"a": 1, "a": 2}')
    with pytest.raises(ValueError, match="duplicate"):
        load_json(p)
