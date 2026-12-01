"""입력 스키마, 기본값 채우기, 검증.

속성 이름·타입·단위·범위는 전부 motorlib 클래스의 props에서 읽는다. 단위는 motorlib 내부 단위(SI)다.
motorlib은 범위 밖 값이나 모르는 키를 조용히 무시하므로, 여기서 먼저 검사해 오류로 돌려준다.
"""

import math
import numbers
import os

from motorlib import properties as P
from motorlib.grain import Grain
from motorlib.grains import grainTypes
from motorlib.motor import MotorConfig
from motorlib.nozzle import Nozzle
from motorlib.propellant import Propellant

from .ric import read_ric, write_ric

# openMotor 0.6.2 GUI의 기본 설정값 (uilib.defaults.DEFAULT_PREFERENCES['general'])
DEFAULT_CONFIG = {
    "maxPressure": 1500 * 6895,
    "maxMassFlux": 2 / 0.001422,
    "maxMachNumber": 0.7,
    "minPortThroat": 2,
    "flowSeparationWarnPercent": 0.05,
    "burnoutWebThres": 0.001 / 39.37,
    "burnoutThrustThres": 0.1,
    "timestep": 0.03,
    "ambPressure": 101325,
    "mapDim": 750,
    "sepPressureRatio": 0.4,
}


def register_grain_type(cls):
    """새 그레인 클래스를 motorlib.grains.grainTypes에 등록한다 (motorlib 수정 없이 확장).
    cls는 motorlib.grain.Grain(보통 FmmGrain)의 서브클래스이고 고유한 geomName을 가져야 한다."""
    if not (isinstance(cls, type) and issubclass(cls, Grain)):
        raise TypeError("grain type must be a subclass of motorlib.grain.Grain")
    if not cls.geomName or grainTypes.get(cls.geomName, cls) is not cls:
        raise ValueError("grain type needs a unique geomName, got {!r}".format(cls.geomName))
    grainTypes[cls.geomName] = cls
    return cls


def _prop_spec(prop):
    spec = {"name": prop.dispName, "unit": prop.unit}
    if isinstance(prop, (P.FloatProperty, P.IntProperty)):
        kind = "float" if isinstance(prop, P.FloatProperty) else "int"
        spec.update(kind=kind, min=prop.min, max=prop.max, default=prop.valueType(prop.getValue()))
    elif isinstance(prop, P.EnumProperty):
        spec.update(kind="enum", values=list(prop.values), default=prop.getValue())
    elif isinstance(prop, P.BooleanProperty):
        spec.update(kind="bool", default=False)
    elif isinstance(prop, P.StringProperty):
        spec.update(kind="str", default="")
    elif isinstance(prop, P.PolygonProperty):
        spec.update(kind="polygon", default=[])
    elif isinstance(prop, P.TabularProperty):
        spec.update(kind="tabs", fields=_schema(prop.collection()), default=[])
    else:  # srm_sim 밖에서 정의한 속성 타입은 검증 없이 그대로 전달
        spec.update(kind="other", default=prop.getValue())
    return spec


def _schema(collection):
    return {key: _prop_spec(prop) for key, prop in collection.props.items()}


def _config_schema():
    schema = _schema(MotorConfig())
    for key, value in DEFAULT_CONFIG.items():
        schema[key]["default"] = value
    return schema


def describe_schema():
    """입력 가능한 모든 속성의 종류·단위·범위·기본값을 반환한다 (등록된 커스텀 그레인 포함)."""
    return {
        "grains": {name: _schema(cls()) for name, cls in grainTypes.items()},
        "nozzle": _schema(Nozzle()),
        "propellant": _schema(Propellant()),
        "config": _config_schema(),
    }


def _coerce(spec, value, path, errors, clip):
    kind = spec["kind"]

    def bad(message):
        errors.append("{}: {}".format(path, message))
        return spec["default"]

    if kind in ("float", "int"):
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            return bad("expected a number, got {!r}".format(value))
        value = float(value)
        if not math.isfinite(value):
            return bad("value is not finite")
        if kind == "int":
            if not value.is_integer():
                return bad("expected an integer, got {}".format(value))
            value = int(value)
        if not spec["min"] <= value <= spec["max"]:
            if clip:
                return type(value)(min(max(value, spec["min"]), spec["max"]))
            return bad("{} is outside the allowed range [{}, {}]".format(value, spec["min"], spec["max"]))
        return value
    if kind == "enum":
        return value if value in spec["values"] else bad("{!r} is not one of {}".format(value, spec["values"]))
    if kind == "bool":
        if type(value).__name__ not in ("bool", "bool_"):
            return bad("expected a bool, got {!r}".format(value))
        return bool(value)
    if kind == "str":
        return value if isinstance(value, str) else bad("expected a string, got {!r}".format(value))
    if kind == "polygon":
        try:
            polygons = [[[float(x), float(y)] for x, y in polygon] for polygon in value]
        except (TypeError, ValueError):
            return bad("expected a list of polygons, each a list of (x, y) points")
        if any(len(polygon) < 3 for polygon in polygons):
            return bad("every polygon needs at least 3 points")
        return polygons
    if kind == "tabs":
        if not isinstance(value, (list, tuple)):
            return bad("expected a list of tabs")
        return [
            _fill(spec["fields"], tab, "{}[{}]".format(path, i), errors, clip, requireAll=True)
            for i, tab in enumerate(value)
        ]
    return value


def _fill(schema, values, path, errors, clip, requireAll=False):
    """values를 검증하고, 빠진 속성은 기본값으로 채운 dict를 반환한다."""
    if not isinstance(values, dict):
        errors.append("{}: expected a dict, got {!r}".format(path, values))
        values = {}
    for key in values:
        if key not in schema:
            errors.append("{}.{}: unknown property".format(path, key))
    out = {}
    for key, spec in schema.items():
        if key in values:
            out[key] = _coerce(spec, values[key], "{}.{}".format(path, key), errors, clip)
        else:
            if requireAll:
                errors.append("{}.{}: missing".format(path, key))
            out[key] = spec["default"]
    return out


def _as_dict(source, label, errors):
    if source is None:
        return {}
    if isinstance(source, (str, os.PathLike)):
        try:
            return read_ric(source)
        except Exception as exc:  # 파일 없음, YAML 오류 등
            errors.append("{}: could not load '{}': {}".format(label, source, exc))
            return {}
    if not isinstance(source, dict):
        errors.append("{}: expected a dict or a .ric path, got {!r}".format(label, source))
        return {}
    return source


def build_motor_dict(spec, base=None, on_out_of_range="error"):
    """부분 입력(spec)을 완전한 motor dict로 만든다. (motor, errors)를 반환하며 errors가 비어 있어야 유효하다.

    spec, base: dict 또는 .ric 경로. 빠진 값은 spec -> base -> 기본값 순으로 채운다.
    grains는 리스트 전체가 교체되고, 그레인마다 빠진 속성만 클래스 기본값으로 채워진다.
    on_out_of_range: "error"(기본)면 범위 밖 값을 오류로, "clip"이면 허용 범위로 잘라 사용한다.
    """
    errors = []
    clip = on_out_of_range == "clip"
    spec = _as_dict(spec, "spec", errors)
    base = _as_dict(base, "base", errors)

    for key in spec:
        if key not in ("nozzle", "propellant", "grains", "config"):
            errors.append("{}: unknown section".format(key))

    def merged(section):
        out = {}
        for source in (base, spec):
            part = source.get(section) or {}
            if isinstance(part, dict):
                out.update(part)
            else:
                errors.append("{}: expected a dict, got {!r}".format(section, part))
        return out

    motor = {
        "nozzle": _fill(_schema(Nozzle()), merged("nozzle"), "nozzle", errors, clip),
        "config": _fill(_config_schema(), merged("config"), "config", errors, clip),
        "propellant": None,
        "grains": [],
    }

    propellant = merged("propellant")
    if propellant:
        motor["propellant"] = _fill(_schema(Propellant()), propellant, "propellant", errors, clip, requireAll=True)

    grains = spec.get("grains", base.get("grains", []))
    if not isinstance(grains, (list, tuple)):
        errors.append("grains: expected a list, got {!r}".format(grains))
        grains = []
    for i, entry in enumerate(grains):
        path = "grains[{}]".format(i)
        grainType = entry.get("type") if isinstance(entry, dict) else None
        if not isinstance(grainType, str) or grainType not in grainTypes:
            errors.append("{}.type: unknown grain type {!r} (available: {})".format(path, grainType, list(grainTypes)))
            continue
        for key in entry:
            if key not in ("type", "properties"):
                errors.append("{}.{}: unknown key".format(path, key))
        props = _fill(_schema(grainTypes[grainType]()), entry.get("properties", {}), path, errors, clip)
        motor["grains"].append({"type": grainType, "properties": props})

    return motor, errors


def load_ric(path):
    """.ric 파일을 완전한 motor dict로 읽는다 (구버전 파일의 빠진 값은 기본값으로 채움)."""
    motor, errors = build_motor_dict(read_ric(path))
    if errors:
        raise ValueError("invalid motor file '{}': {}".format(path, "; ".join(errors)))
    return motor


def save_ric(path, spec, base=None):
    """입력 dict를 openMotor GUI에서 열 수 있는 .ric로 저장한다. 입력이 잘못됐으면 ValueError."""
    motor, errors = build_motor_dict(spec, base)
    if errors:
        raise ValueError("invalid motor input: {}".format("; ".join(errors)))
    write_ric(path, motor)
    return motor
