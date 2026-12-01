"""시뮬레이션 실행(단일/배치)과 결과 구조, 리샘플링."""

import importlib
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from functools import partial
from typing import Dict, List, Optional

import numpy as np
from motorlib.motor import Motor
from motorlib.simResult import SimAlertLevel, alertLevelNames, alertTypeNames

from .inputs import build_motor_dict


@dataclass
class Alert:
    level: str  # "Error" | "Warning" | "Message"
    type: str  # "Geometry" | "Constraint" | "Value"
    description: str
    location: Optional[str] = None


@dataclass
class SimResult:
    """시뮬레이션 1회의 결과. pickle 가능하며 motorlib 객체를 들고 있지 않다."""

    ok: bool = False  # 시뮬레이션이 끝까지 돌았고 Error alert가 없을 때만 True
    failure_reason: Optional[str] = None
    alerts: List[Alert] = field(default_factory=list)
    # 시계열. 단일 채널은 (T,), 그레인별 채널은 (T, 그레인 수)
    channels: Dict[str, np.ndarray] = field(default_factory=dict)
    summary: Dict[str, object] = field(default_factory=dict)
    motor: Optional[dict] = None  # 기본값까지 채워진 실제 입력
    elapsed: float = 0.0  # 소요 시간 [s]

    def to_dict(self):
        out = asdict(self)
        out["channels"] = {name: data.tolist() for name, data in self.channels.items()}
        return out


def _summary(simRes):
    return {
        "impulse": simRes.getImpulse(),  # 총역적 [Ns]
        "burnTime": simRes.getBurnTime(),  # [s]
        "averageForce": simRes.getAverageForce(),  # [N]
        "maxForce": simRes.channels["force"].getMax(),
        "averagePressure": simRes.getAveragePressure(),  # [Pa]
        "maxPressure": simRes.getMaxPressure(),
        "designation": simRes.getDesignation(),  # 예: "K915"
        "fullDesignation": simRes.getFullDesignation(),
        "impulseClassPercentage": simRes.getImpulseClassPercentage(),
        "isp": simRes.getISP(),  # [s]
        "initialKn": simRes.getInitialKN(),
        "peakKn": simRes.getPeakKN(),
        "propellantMass": simRes.getPropellantMass(),  # [kg]
        "propellantLength": simRes.getPropellantLength(),  # [m]
        "maxPropellantDiameter": simRes.getMaxPropellantDiameter(),
        "volumeLoading": simRes.getVolumeLoading(),  # [%]
        "portRatio": simRes.getPortRatio(),  # port/throat, 포트가 없으면 None
        "peakMassFlux": simRes.getPeakMassFlux(),  # [kg/(m^2*s)]
        "peakMassFluxGrain": simRes.getPeakMassFluxLocation(),
        "peakMachNumber": simRes.getPeakMachNumber(),
        "peakMachNumberGrain": simRes.getPeakMachNumberLocation(),
        "minExitPressure": simRes.getMinExitPressure(),
        "idealThrustCoeff": simRes.getIdealThrustCoefficient(),
        "adjustedThrustCoeff": simRes.getAdjustedThrustCoefficient(),
    }


def _plain(value):
    return value.item() if isinstance(value, np.generic) else value


def simulate(spec, base=None, on_out_of_range="error", max_steps=100000, max_time=None):
    """모터 하나를 시뮬레이션한다. 어떤 입력에도 예외를 던지지 않고 SimResult를 반환한다.

    spec, base, on_out_of_range: build_motor_dict 참고 (dict 또는 .ric 경로).
    max_steps / max_time: 타임스텝 수 / 실행 시간[s] 상한. 넘으면 중단하고 실패로 반환한다.
    """
    start = time.perf_counter()
    result = SimResult()
    try:
        result.motor, errors = build_motor_dict(spec, base, on_out_of_range)
        if errors:
            result.failure_reason = "invalid input: " + "; ".join(errors)
            return result

        steps = [0]
        aborted = []

        def callback(_progress):
            steps[0] += 1
            if steps[0] >= max_steps:
                aborted.append("max_steps ({}) exceeded".format(max_steps))
            elif max_time is not None and time.perf_counter() - start > max_time:
                aborted.append("max_time ({} s) exceeded".format(max_time))
            return bool(aborted)

        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            simRes = Motor(result.motor).runSimulation(callback)
            result.alerts = [
                Alert(alertLevelNames[a.level], alertTypeNames[a.type], a.description, a.location)
                for a in simRes.alerts
            ]
            result.channels = {
                name: np.asarray(channel.getData(), dtype=float) for name, channel in simRes.channels.items()
            }
            errorAlerts = simRes.getAlertsByLevel(SimAlertLevel.ERROR)
            if aborted:
                result.failure_reason = "aborted: " + aborted[0]
            elif errorAlerts:
                result.failure_reason = "; ".join(
                    "{}: {}".format(a.location, a.description) if a.location else a.description for a in errorAlerts
                )
            elif not simRes.success:
                result.failure_reason = "simulation did not complete"
            elif not all(np.all(np.isfinite(data)) for data in result.channels.values()):
                result.failure_reason = "simulation produced non-finite values"
            if simRes.success:
                result.summary = {key: _plain(value) for key, value in _summary(simRes).items()}
            result.ok = result.failure_reason is None
    except Exception as exc:  # motorlib 내부 예외(FMM 실패 등)도 결과로 돌려준다
        result.ok = False
        result.failure_reason = "exception: {}: {}".format(type(exc).__name__, exc)
    finally:
        result.elapsed = time.perf_counter() - start
    return result


def _init_worker(plugins):
    for module in plugins:
        importlib.import_module(module)


def make_pool(n_workers=None, plugins=()):
    """배치용 프로세스 풀. 여러 배치에 재사용하려면 만들어서 simulate_batch(pool=...)에 넘긴다.
    plugins: 커스텀 그레인을 등록하는 모듈 이름들. 워커 프로세스마다 import된다."""
    return ProcessPoolExecutor(max_workers=n_workers, initializer=_init_worker, initargs=(tuple(plugins),))


def simulate_batch(specs, n_workers=None, plugins=(), pool=None, **kwargs):
    """여러 입력을 병렬로 시뮬레이션해 입력 순서대로 SimResult 리스트를 반환한다.

    n_workers: 프로세스 수(None이면 CPU 수). 1이면 현재 프로세스에서 순차 실행.
    pool: make_pool()로 만든 풀을 재사용할 때 지정. kwargs는 simulate()에 전달된다.
    Windows에서는 호출하는 스크립트에 `if __name__ == "__main__":` 가드가 필요하다.
    """
    specs = list(specs)
    run = partial(simulate, **kwargs)
    if pool is None and (n_workers == 1 or len(specs) <= 1):
        _init_worker(plugins)
        return [run(spec) for spec in specs]

    ownPool = pool is None
    if ownPool:
        pool = make_pool(n_workers, plugins)
    try:
        futures = [pool.submit(run, spec) for spec in specs]
        results = []
        for future in futures:
            try:
                results.append(future.result())
            except Exception as exc:  # 워커 프로세스가 죽은 경우 등
                reason = "worker failed: {}: {}".format(type(exc).__name__, exc)
                results.append(SimResult(failure_reason=reason))
        return results
    finally:
        if ownPool:
            pool.shutdown()


def resample(result, t_grid, channel="force", fill=0.0):
    """결과의 한 채널을 고정 시간 격자 t_grid[s]로 선형 보간한다.

    연소 종료 이후(및 실패한 결과)는 fill 값으로 채운다. 그레인별 채널은 (len(t_grid), 그레인 수)를 반환한다.
    """
    t_grid = np.asarray(t_grid, dtype=float)
    time_ = result.channels.get("time", np.empty(0))
    data = result.channels.get(channel, np.empty(0))
    if not result.ok or time_.size < 2:
        return np.full(t_grid.shape, fill, dtype=float)
    if data.ndim == 1:
        return np.interp(t_grid, time_, data, left=fill, right=fill)
    return np.stack([np.interp(t_grid, time_, column, left=fill, right=fill) for column in data.T], axis=-1)


def resample_batch(results, t_grid, channel="force", fill=0.0):
    """단일 값 채널(force, pressure, kn 등)을 (결과 수, len(t_grid)) 배열로 묶는다."""
    return np.stack([resample(result, t_grid, channel, fill) for result in results])
