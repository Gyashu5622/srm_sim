import copy
import importlib.util
from pathlib import Path

import motorlib
import numpy as np
import pytest
import yaml

import srm_sim
from srm_sim import example_motor, simulate

ROOT = Path(__file__).resolve().parents[1]
TEST1 = ROOT / "test1.ric"
OPENMOTOR = Path(motorlib.__file__).resolve().parents[1]
REGRESSION = sorted((OPENMOTOR / "test" / "data" / "regression").glob("*/test.yaml"))
FAST = {"config": {"mapDim": 250}}


def fast(spec):
    spec = copy.deepcopy(spec)
    spec.setdefault("config", {})["mapDim"] = 250
    return spec


def test_version():
    assert srm_sim.OPENMOTOR_VERSION == "0.6.2"
    assert srm_sim._check_openmotor_version() == "0.6.2"


def test_default_config_matches_gui_defaults():
    path = OPENMOTOR / "uilib" / "defaults.py"
    if not path.exists():
        pytest.skip("uilib not available")
    spec = importlib.util.spec_from_file_location("om_defaults", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    general = module.DEFAULT_PREFERENCES["general"]
    assert srm_sim.DEFAULT_CONFIG == {key: general[key] for key in srm_sim.DEFAULT_CONFIG}
    assert set(srm_sim.DEFAULT_CONFIG) == set(srm_sim.describe_schema()["config"])


def test_test1_matches_gui():
    res = simulate(TEST1)
    assert res.ok, res.failure_reason
    assert res.summary["impulse"] == pytest.approx(1276.9, abs=0.5)
    assert res.summary["burnTime"] == pytest.approx(1.41, abs=1e-6)

    grains = copy.deepcopy(res.motor["grains"])
    for grain in grains:
        grain["properties"]["inhibitedEnds"] = "Neither"
    res = simulate({"grains": grains}, base=TEST1)
    assert res.ok, res.failure_reason
    assert res.summary["impulse"] == pytest.approx(1290, abs=1)
    assert res.summary["burnTime"] == pytest.approx(1.38, abs=1e-6)
    assert res.summary["designation"] == "K915"
    assert res.channels["time"].shape == res.channels["force"].shape == res.channels["pressure"].shape
    assert res.channels["massFlux"].shape == (len(res.channels["time"]), 4)


@pytest.mark.parametrize("testFile", REGRESSION, ids=lambda p: p.parent.name)
def test_openmotor_regression(testFile):
    """openMotor 자체 회귀 테스트 모터(0.4.0 형식 .ric)를 읽어 기록된 통계와 비교한다."""
    test = yaml.safe_load(testFile.read_text())
    res = simulate(OPENMOTOR / "test" / test["motor"])
    assert res.ok, res.failure_reason
    stats = test["data"]["regression"][-1]["stats"]
    assert res.summary["propellantMass"] == pytest.approx(stats["propMass"], rel=0.01)
    assert res.summary["burnTime"] == pytest.approx(stats["burnTime"], rel=0.05)
    assert res.summary["isp"] == pytest.approx(stats["isp"], rel=0.05)


@pytest.mark.parametrize("grainType", srm_sim.EXAMPLE_GRAIN_TYPES)
def test_every_grain_type(grainType):
    res = simulate(fast(example_motor(grainType)))
    assert res.ok, res.failure_reason
    assert res.summary["impulse"] > 0
    assert not [a for a in res.alerts if a.level == "Error"]


def test_examples_cover_all_openmotor_types():
    assert set(srm_sim.EXAMPLE_GRAIN_TYPES) == set(srm_sim.describe_schema()["grains"]) - {"Polar Test"}


def broken(**changes):
    spec = example_motor("BATES")
    for path, value in changes.items():
        section, key = path.split("__")
        target = spec["grains"][0]["properties"] if section == "grain" else spec.setdefault(section, {})
        target[key] = value
    return spec


@pytest.mark.parametrize(
    "spec, expected",
    [
        (broken(nozzle__throat=0), "Throat diameter must not be 0"),
        (broken(grain__coreDiameter=0.06), "Core diameter must be less than grain diameter"),
        (broken(grain__coreDiameter=99), "outside the allowed range"),
        (broken(grain__coreDiameter="big"), "expected a number"),
        (broken(grain__coreDiameter=float("nan")), "not finite"),
        (broken(grain__inhibitedEnds="Left"), "is not one of"),
        (broken(grain__wingSpan=1.0), "unknown property"),
        (broken(config__mapDim=10), "outside the allowed range"),
        ({**example_motor(), "grains": []}, "at least one propellant grain"),
        ({**example_motor(), "grains": [{"type": "Nope", "properties": {}}]}, "unknown grain type"),
        ({**example_motor(), "propellant": None}, "must have a propellant"),
        ({**example_motor(), "propellant": {"name": "x", "density": 1700}}, "propellant.tabs: missing"),
        ({**example_motor(), "nozzle": {**example_motor()["nozzle"], "throat": 0.05, "exit": 0.06}},
         "did not generate thrust"),
        ("no_such_file.ric", "could not load"),
        (12345, "expected a dict or a .ric path"),
    ],
)
def test_bad_input_returns_failure(spec, expected):
    res = simulate(spec)
    assert not res.ok
    assert expected in res.failure_reason


def test_openmotor_alerts_are_structured():
    res = simulate(broken(nozzle__throat=0))
    assert [(a.level, a.type, a.description, a.location) for a in res.alerts] == [
        ("Error", "Geometry", "Throat diameter must not be 0", "Nozzle")
    ]
    res = simulate(broken(nozzle__throat=0.015, nozzle__exit=0.03))  # port/throat 경고
    assert res.ok and any(a.level == "Warning" for a in res.alerts)


def test_broken_ric_file(tmp_path):
    path = tmp_path / "bad.ric"
    path.write_text("data: [unclosed")
    assert "could not load" in simulate(path).failure_reason
    path.write_text("!!python/object/apply:os.system ['echo unsafe']")
    assert "could not load" in simulate(path).failure_reason


def test_limits_and_clip():
    res = simulate(example_motor(), max_steps=5)
    assert not res.ok and "max_steps" in res.failure_reason
    res = simulate(broken(grain__coreDiameter=99), on_out_of_range="clip")
    assert res.motor["grains"][0]["properties"]["coreDiameter"] == 5


def test_ric_round_trip(tmp_path):
    spec = fast(example_motor("Custom Grain"))
    spec["grains"].insert(0, example_motor("Finocyl")["grains"][0])
    spec["config"]["timestep"] = np.float32(0.02)  # numpy 값도 저장 가능해야 함
    path = tmp_path / "out.ric"
    saved = srm_sim.save_ric(path, spec)
    assert srm_sim.load_ric(path) == saved
    assert "numpy" not in path.read_text()
    a, b = simulate(spec), simulate(path)
    assert a.ok and b.ok
    np.testing.assert_array_equal(a.channels["force"], b.channels["force"])
    with pytest.raises(ValueError):
        srm_sim.save_ric(path, broken(grain__coreDiameter=99))


def test_saved_ric_loads_with_openmotor_gui_loader(tmp_path):
    """GUI가 쓰는 uilib.fileIO.loadFile로 저장 파일을 읽는다 (PyQt6가 있을 때만)."""
    pytest.importorskip("PyQt6")
    from uilib.fileIO import fileTypes, loadFile
    from motorlib.motor import Motor

    path = tmp_path / "gui.ric"
    saved = srm_sim.save_ric(path, fast(example_motor("Star Grain")), base=TEST1)
    data = loadFile(str(path), fileTypes.MOTOR)
    assert data == saved
    assert Motor(data).getDict() == saved


def test_batch_matches_single_and_keeps_order():
    specs = [fast(example_motor(t)) for t in ("BATES", "Finocyl", "End Burner")]
    specs.insert(1, broken(nozzle__throat=0))
    single = [simulate(spec) for spec in specs]
    batch = srm_sim.simulate_batch(specs, n_workers=2)
    assert [r.ok for r in batch] == [True, False, True, True]
    for a, b in zip(single, batch):
        assert a.failure_reason == b.failure_reason
        np.testing.assert_array_equal(a.channels["force"], b.channels["force"])


def test_custom_grain_type_in_workers():
    import dummy_grain  # noqa: F401  (등록)

    props = {"diameter": 0.05, "length": 0.1, "coreRadius": 0.01, "amplitude": 0.3, "lobes": 5}
    spec = fast(example_motor())
    spec["grains"] = [{"type": "Polar Test", "properties": props}]
    assert "coreRadius" in srm_sim.describe_schema()["grains"]["Polar Test"]
    local = simulate(spec)
    assert local.ok, local.failure_reason
    with srm_sim.make_pool(2, plugins=["dummy_grain"]) as pool:
        remote = srm_sim.simulate_batch([spec, spec], pool=pool)
    assert all(r.ok for r in remote)
    np.testing.assert_array_equal(local.channels["force"], remote[1].channels["force"])
    spec["grains"][0]["properties"]["amplitude"] = 5
    assert "outside the allowed range" in simulate(spec).failure_reason


def test_resample():
    ok, bad = simulate(example_motor()), simulate(broken(nozzle__throat=0))
    grid = np.linspace(0, 5, 101)
    force = srm_sim.resample(ok, grid)
    assert force.shape == (101,)
    assert force[grid > ok.summary["burnTime"]].max() == 0
    assert np.trapz(force, grid) == pytest.approx(np.trapz(ok.channels["force"], ok.channels["time"]), rel=0.02)
    assert srm_sim.resample(ok, grid, "mass").shape == (101, 1)
    stacked = srm_sim.resample_batch([ok, bad], grid, "pressure")
    assert stacked.shape == (2, 101) and not stacked[1].any()
    assert np.isnan(srm_sim.resample(bad, grid, fill=np.nan)).all()
