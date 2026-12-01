# srm_sim 출력 형식

`simulate(spec, base=None)`가 반환하는 `SimResult`의 형식이다. 입력 형식은 [INPUT_FORMAT.md](INPUT_FORMAT.md) 참고.

기준: openMotor 0.6.2. 단위는 SI다.

## 1. 기본 규칙

- `simulate`는 어떤 입력에도 **예외를 던지지 않고** 항상 `SimResult` 하나를 반환한다.
- 결과를 쓰기 전에 **`ok`를 먼저 확인**한다. `ok=False`이면 `channels`와 `summary`가 비어 있거나 일부만 있을 수 있다 (4절).
- `simulate_batch(specs)`는 입력과 같은 순서의 `SimResult` 리스트를 반환한다.
- `SimResult`는 pickle 가능하고, `to_dict()`로 JSON 직렬화 가능한 dict가 된다 (배열은 리스트로 변환).

## 2. SimResult

| 필드 | 타입 | 내용 |
|---|---|---|
| `ok` | bool | 시뮬레이션이 끝까지 돌았고 Error alert가 없으면 True |
| `failure_reason` | str 또는 None | 실패 원인. `ok=True`이면 None |
| `channels` | dict[str, ndarray] | 시계열 (3절) |
| `summary` | dict | 요약 통계 (5절) |
| `alerts` | list[Alert] | openMotor의 경고/에러 (6절) |
| `motor` | dict 또는 None | 기본값까지 채워진 실제 입력. 형식은 입력과 동일 |
| `elapsed` | float | 이 시뮬레이션의 소요 시간 [s] |

## 3. channels (시계열)

값은 전부 `float64` numpy 배열이다. 행 수 `T`는 모터마다 다르고, `G`는 그레인 수다.
그레인별 채널의 열 순서는 입력 `grains` 리스트 순서(앞 → 노즐)와 같다.

| 키 | shape | 단위 | 내용 |
|---|---|---|---|
| `time` | (T,) | s | 시간. 0에서 시작해 `timestep` 간격 |
| `force` | (T,) | N | 추력 |
| `pressure` | (T,) | Pa | 연소실 압력 |
| `kn` | (T,) | - | Kn (연소 면적 / 노즐 목 면적) |
| `volumeLoading` | (T,) | % | 연소실 체적 중 추진제가 차지하는 비율 |
| `exitPressure` | (T,) | Pa | 노즐 출구 압력 |
| `dThroat` | (T,) | m | 목 직경의 누적 변화량 (침식 +, 슬래그 -) |
| `mass` | (T, G) | kg | 그레인별 남은 추진제 질량 |
| `massFlow` | (T, G) | kg/s | 그레인 끝단을 지나는 질량 유량. 앞 그레인부터 누적되므로 **마지막 열이 모터 전체 유량** |
| `massFlux` | (T, G) | kg/(m²·s) | 그레인 포트 끝단의 질량 유속 |
| `regression` | (T, G) | m | 그레인별 누적 연소 깊이 |
| `web` | (T, G) | m | 그레인별 남은 web 두께 |
| `machNumber` | (T, G) | - | 그레인 코어의 마하수 |

알아둘 점:

- **첫 행(t=0)**: `force`, `exitPressure`, `massFlow`, `massFlux`, `machNumber`는 0이고, `pressure`와 `kn`은 점화 직후 값이다. 추력은 두 번째 행부터 나온다.
- **마지막 행**: 추력이 종료 기준(`burnoutThrustThres`) 아래로 떨어진 시점이며 보통 `force=0`이다. `time[-1]`이 연소 시간이다.
- **T**: `연소 시간 / timestep + 1`. 기본 timestep 0.03 s에서 수십~수백 행이다.
- 다 탄 그레인은 `mass`, `massFlux`, `web`가 0으로 기록된다. 종료 직전 행에는 `mass`에 미량의 잔여값이, `web`에 아주 작은 음수가 남을 수 있다.
- `massFlow`는 한 스텝 늦게 반영되어 두 번째 행까지 0이다.

### 고정 길이로 변환

`T`가 모터마다 다르므로, 고정 길이 배열이 필요하면 `resample`을 쓴다.

```python
grid = np.linspace(0, t_end, n)
resample(result, grid, channel="force", fill=0.0)        # (n,), 그레인별 채널이면 (n, G)
resample_batch(results, grid, channel="force", fill=0.0)  # (결과 수, n), 단일 값 채널만
```

- 선형 보간이다. 연소 종료 이후 구간은 `fill`로 채운다.
- **`ok=False`인 결과는 전체가 `fill`**이다. 실패와 "추력 0"을 구분하려면 `ok`를 따로 보거나 `fill=np.nan`을 쓴다.
- `t_end`가 연소 시간보다 짧으면 뒷부분이 잘린다.

## 4. 실패 유형별 반환 내용

| 유형 | `failure_reason` 시작 | `alerts` | `channels` | `summary` |
|---|---|---|---|---|
| 성공 | None | Warning이 있을 수 있음 | 전체 | 전체 |
| 입력 오류 (모르는 키, 타입, 범위, 파일 읽기 실패) | `invalid input: ` | 비어 있음 | `{}` | `{}` |
| openMotor 사전 검사 에러 (형상·노즐·추진제 제약 위반) | `<위치>: <에러 메시지>` | Error 포함 | 키는 있으나 길이 0 | `{}` |
| 추력이 나오지 않음 | `Motor: Motor did not generate thrust...` | Error 포함 | 있음 (2행 정도) | 있음 |
| 스텝/시간 제한 초과 (`max_steps`, `max_time`) | `aborted: ` | 그때까지의 것 | 중단 시점까지 | `{}` |
| 계산 결과에 NaN/inf | `simulation produced non-finite values` | 있을 수 있음 | 있음 | 있음 |
| 내부 예외 | `exception: <예외 이름>: ...` | 비어 있음 | `{}` | `{}` |
| 배치 워커 프로세스 종료 | `worker failed: ` | 비어 있음 | `{}` | `{}` (`motor`도 None) |

- Error가 여러 개면 `failure_reason`에 `; `로 이어 붙인다. 개별 항목은 `alerts`에서 읽는다.
- `failure_reason`의 문구는 사람이 읽기 위한 것이다. 코드에서 분기할 때는 위 표의 접두어나 `alerts`를 쓴다.

## 5. summary (요약 통계)

시뮬레이션이 끝까지 돈 경우에만 채워지며, 그때는 아래 24개 키가 전부 있다. 값은 파이썬 기본 타입이다.

| 키 | 타입 | 단위 | 내용 |
|---|---|---|---|
| `impulse` | float | N·s | 총역적 (Σ 추력 × timestep) |
| `burnTime` | float | s | 연소 시간 (`time[-1]`) |
| `averageForce` | float | N | 평균 추력. t=0 행을 포함한 전체 샘플의 평균 |
| `maxForce` | float | N | 최대 추력 |
| `averagePressure` | float | Pa | 평균 연소실 압력 (전체 샘플 평균) |
| `maxPressure` | float | Pa | 최대 연소실 압력 |
| `isp` | float | s | 비추력 = impulse / (propellantMass × 9.80665) |
| `designation` | str | - | 모터 등급. 예: `"K915"` (등급 문자 + 평균 추력). 총역적이 1.25 N·s 미만이면 `"N/A"` |
| `fullDesignation` | str | - | 총역적을 앞에 붙인 등급. 예: `"1290K915"` |
| `impulseClassPercentage` | float | - | 해당 등급 구간 안에서의 위치 (0 ~ 1) |
| `initialKn` | float | - | 초기 Kn |
| `peakKn` | float | - | 최대 Kn |
| `propellantMass` | float | kg | 초기 추진제 질량 |
| `propellantLength` | float | m | 그레인 길이의 합 |
| `maxPropellantDiameter` | float | m | 그레인 외경의 최댓값 |
| `volumeLoading` | float | % | 초기 체적 충전율 |
| `portRatio` | float 또는 None | - | 마지막 그레인의 초기 포트 면적 / 목 면적. 포트가 없는 End Burner면 None |
| `peakMassFlux` | float | kg/(m²·s) | 최대 질량 유속 |
| `peakMassFluxGrain` | int | - | 최대 질량 유속이 나온 그레인 인덱스 (0부터) |
| `peakMachNumber` | float | - | 최대 코어 마하수 |
| `peakMachNumberGrain` | int | - | 최대 마하수가 나온 그레인 인덱스 (0부터) |
| `minExitPressure` | float | Pa | 출구 압력 최솟값. t=0 행(0)을 포함하므로 보통 0 |
| `idealThrustCoeff` | float | - | 평균 압력에서의 이상 추력계수 |
| `adjustedThrustCoeff` | float | - | 노즐 손실을 반영한 추력계수 |

## 6. alerts

`Alert` 객체의 리스트이며 openMotor가 낸 것을 그대로 옮긴다.

| 필드 | 타입 | 값 |
|---|---|---|
| `level` | str | `"Error"`, `"Warning"`, `"Message"` |
| `type` | str | `"Geometry"`, `"Constraint"`, `"Value"` |
| `description` | str | 영문 설명 |
| `location` | str 또는 None | `"Grain 1"`(1부터), `"Nozzle"`, `"Motor"`, `"Propellant"`, `"N/A"` 등 |

- **Error**가 하나라도 있으면 `ok=False`다.
- **Warning만 있으면 `ok=True`**다. 설계가 한계를 넘었다는 뜻이지만 결과는 정상적으로 나온다.

시뮬레이션 후에 나오는 주요 Warning:

| description | 조건 |
|---|---|
| `Initial port/throat ratio of X was less than Y` | port/throat 비가 `minPortThroat` 미만 |
| `Peak mass flux exceeded configured limit` | 최대 질량 유속 > `maxMassFlux` |
| `Max pressure exceeded configured limit` | 최대 압력 > `maxPressure` |
| `Max core Mach number exceeded configured limit` | 최대 마하수 > `maxMachNumber` |
| `Max core Mach number exceeded allowable subsonic limit (M>1.0)` | 최대 마하수 ≥ 1 |
| `Low exit pressure, nozzle flow may separate` | 출구 압력이 낮은 시간 비율이 기준 초과 |
| `Chamber pressure deviated from propellant's entered ranges. Results may not be accurate.` | 압력이 추진제 tabs의 압력 구간 밖 |

이 밖에 형상 관련 Warning(핀·슬롯이 외경을 넘는 경우 등)이 있다. 문구가 아니라 수치로 판정하려면 `summary`의 값을 직접 비교하는 편이 안정적이다.

## 7. 예시

```python
res = simulate("test1.ric")

res.ok                         # True
res.failure_reason             # None
res.summary["impulse"]         # 1276.9
res.summary["burnTime"]        # 1.41
res.summary["designation"]     # "J887"
res.channels["time"].shape     # (48,)
res.channels["force"].shape    # (48,)
res.channels["massFlux"].shape # (48, 4)   그레인 4개
res.alerts                     # []
```

```python
res = simulate({"nozzle": {"throat": 0}}, base="test1.ric")

res.ok                # False
res.failure_reason    # "Nozzle: Throat diameter must not be 0"
res.alerts[0]         # Alert(level="Error", type="Geometry",
                      #       description="Throat diameter must not be 0", location="Nozzle")
res.summary           # {}
```

## 8. 실행 시간

그레인 1개짜리 모터 1회 기준 (Windows, `scripts/benchmark.py`).

| 그레인 종류 | mapDim 250 | 500 | 750 | 1000 |
|---|---:|---:|---:|---:|
| 해석식 (BATES, End Burner, Rod and Tube, Conical) | 0.03 s | 0.03 s | 0.03 s | 0.03 s |
| FMM (그 외 전부) | 0.1 s | 0.3 s | 1.2 s | 2.4 s |

FMM 그레인은 그레인 수에 비례해 늘어난다 (같은 그레인 4개면 약 4배).
`simulate_batch`는 프로세스 수만큼 병렬로 실행한다.
