"""srm_sim: openMotor(motorlib) 기반 고체 로켓 모터 시뮬레이터 래퍼."""

import warnings
from importlib import metadata

OPENMOTOR_VERSION = "0.6.2"  # 이 패키지가 검증된 openMotor 버전


def _check_openmotor_version():
    try:
        installed = metadata.version("openMotor")
    except metadata.PackageNotFoundError:
        installed = None
    if installed != OPENMOTOR_VERSION:
        warnings.warn(
            "srm_sim is written for openMotor {} but found {}; results may differ.".format(
                OPENMOTOR_VERSION, installed or "no installed openMotor package"
            ),
            stacklevel=3,
        )
    return installed


_check_openmotor_version()

from .examples import EXAMPLE_GRAIN_TYPES, example_motor  # noqa: E402
from .inputs import (  # noqa: E402
    DEFAULT_CONFIG,
    build_motor_dict,
    describe_schema,
    load_ric,
    register_grain_type,
    save_ric,
)
from .sim import Alert, SimResult, make_pool, resample, resample_batch, simulate, simulate_batch  # noqa: E402

__all__ = [
    "OPENMOTOR_VERSION", "DEFAULT_CONFIG", "EXAMPLE_GRAIN_TYPES", "Alert", "SimResult",
    "build_motor_dict", "describe_schema", "example_motor", "load_ric", "make_pool",
    "register_grain_type", "resample", "resample_batch", "save_ric", "simulate", "simulate_batch",
]
