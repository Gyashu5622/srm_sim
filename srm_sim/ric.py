"""openMotor .ric (YAML) 읽기/쓰기. uilib 없이 동작한다."""

import numbers

import yaml

RIC_VERSION = (0, 6, 2)
_MOTOR_FILE_TYPE = 3  # uilib.fileIO.fileTypes.MOTOR
_FILETYPE_TAG = "tag:yaml.org,2002:python/object/apply:uilib.fileIO.fileTypes"
_TUPLE_TAG = "tag:yaml.org,2002:python/tuple"


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor(_FILETYPE_TAG, lambda loader, node: loader.construct_sequence(node)[0])
_Loader.add_constructor(_TUPLE_TAG, lambda loader, node: loader.construct_sequence(node))


class _FileType:
    """저장 시 GUI가 기대하는 fileTypes 태그로 출력하기 위한 표식."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _FileType, lambda dumper, _: dumper.represent_sequence(_FILETYPE_TAG, [_MOTOR_FILE_TYPE])
)
_Dumper.add_representer(tuple, lambda dumper, data: dumper.represent_sequence(_TUPLE_TAG, list(data)))


def _tabularize(prop):
    """0.3.0 이하의 단일 burn rate 추진제를 tabs 형식으로 바꾼다."""
    tab = {key: prop[key] for key in ("a", "n", "k", "t", "m")}
    tab.update(minPressure=0, maxPressure=1.0342e7)
    return {"name": prop["name"], "density": prop["density"], "tabs": [tab]}


def _migrate(data, version):
    """구버전 모터 데이터를 0.6.2 형식으로 올린다 (uilib.fileIO의 모터 마이그레이션과 동일한 결과).
    빠진 config 값과 Finocyl의 invertedFins는 입력 병합 단계에서 GUI 기본값으로 채워진다."""
    if version < (0, 3, 0):
        nozzle = data["nozzle"]
        nozzle.update(divAngle=15, convAngle=55, throatLength=0.35 * nozzle["throat"])
    if version < (0, 4, 0) and data.get("propellant") and "tabs" not in data["propellant"]:
        data["propellant"] = _tabularize(data["propellant"])
    data.get("config", {}).pop("igniterPressure", None)
    return data


def read_ric(path):
    """.ric 모터 파일을 읽어 motor dict(nozzle, propellant, grains, config)를 반환한다."""
    with open(path, "r", encoding="utf-8") as handle:
        content = yaml.load(handle, Loader=_Loader)
    if not isinstance(content, dict) or not {"data", "type", "version"} <= set(content):
        raise ValueError("required fields (data, type, version) are missing from the file")
    if content["type"] != _MOTOR_FILE_TYPE:
        raise ValueError("file is not an openMotor motor file")
    version = tuple(content["version"])
    if version > RIC_VERSION:
        raise ValueError("file is from a newer openMotor version {}".format(version))
    return _migrate(content["data"], version)


def _plain(value):
    """numpy 값 등을 YAML로 안전하게 쓸 수 있는 파이썬 기본 타입으로 바꾼다."""
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)) or hasattr(value, "tolist"):
        value = value.tolist() if hasattr(value, "tolist") else value
        return [_plain(item) for item in value] if isinstance(value, (list, tuple)) else _plain(value)
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        return float(value)
    return value


def write_ric(path, motor):
    """완전한 motor dict를 openMotor GUI(0.6.2)가 여는 .ric 형식으로 저장한다."""
    content = {"data": _plain(motor), "type": _FileType(), "version": RIC_VERSION}
    with open(path, "w", encoding="utf-8") as handle:
        yaml.dump(content, handle, Dumper=_Dumper)
