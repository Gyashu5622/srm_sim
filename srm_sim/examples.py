"""그레인 타입별 유효한 예시 입력 (SI 단위)."""

import copy

_PROPELLANT = {
    "name": "MIT - Cherry Limeade",
    "density": 1670,
    "tabs": [{"minPressure": 0, "maxPressure": 6.895e6, "a": 3.517054143255937e-05, "n": 0.3273,
              "k": 1.21, "t": 2800, "m": 23.67}],
}
_NOZZLE = {"throat": 0.008, "exit": 0.02, "efficiency": 0.9, "divAngle": 15, "convAngle": 45,
           "throatLength": 0.002, "slagCoeff": 0, "erosionCoeff": 0}

# 외경 50 mm, 길이 100 mm 그레인 하나짜리 모터 기준의 타입별 속성
_GRAIN_PROPS = {
    "BATES": {"coreDiameter": 0.02},
    "End Burner": {},
    "Conical": {"forwardCoreDiameter": 0.015, "aftCoreDiameter": 0.025},
    "Rod and Tube": {"coreDiameter": 0.03, "rodDiameter": 0.01, "supportDiameter": 0.004},
    "Finocyl": {"coreDiameter": 0.0127, "numFins": 4, "finWidth": 0.004, "finLength": 0.008,
                "invertedFins": False},
    "Star Grain": {"numPoints": 5, "pointLength": 0.012, "pointWidth": 0.006},
    "Moon Burner": {"coreOffset": 0.008, "coreDiameter": 0.015},
    "X Core": {"slotWidth": 0.005, "slotLength": 0.015},
    "C Grain": {"slotWidth": 0.006, "slotOffset": 0.008},
    "D Grain": {"slotOffset": 0.008},
    "Custom Grain": {"points": [[[-0.008, -0.008], [0.008, -0.008], [0.008, 0.008], [-0.008, 0.008]]],
                     "dxfUnit": "m"},
}

EXAMPLE_GRAIN_TYPES = list(_GRAIN_PROPS)


def example_motor(grain_type="BATES", n_grains=1):
    """grain_type 그레인 n_grains개로 이루어진 유효한 모터 입력 dict를 반환한다."""
    props = {"diameter": 0.05, "length": 0.1}
    if grain_type != "End Burner":
        props["inhibitedEnds"] = "Neither"
    props.update(_GRAIN_PROPS[grain_type])
    nozzle = dict(_NOZZLE)
    if grain_type == "End Burner":  # 연소 면적이 작아 더 작은 노즐이 필요
        nozzle.update(throat=0.004, exit=0.012, throatLength=0.001)
    return copy.deepcopy({
        "grains": [{"type": grain_type, "properties": props}] * n_grains,
        "nozzle": nozzle,
        "propellant": _PROPELLANT,
    })
