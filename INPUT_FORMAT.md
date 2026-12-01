# srm_sim 입력 형식

시뮬레이터에 넘기는 모터 설계 1건의 형식이다. 호출은 `simulate(spec, base=None)`이고,
`spec`은 아래 형식의 dict 또는 같은 내용을 담은 openMotor `.ric` 파일 경로다.

기준: openMotor 0.6.2. 허용 범위의 원본은 코드이며 `srm_sim.describe_schema()`로 확인할 수 있다.

## 1. 전체 구조

```python
spec = {
    "grains":     [Grain, ...],   # 1개 이상. 리스트 순서 = 모터 앞(head)에서 노즐 방향
    "nozzle":     Nozzle,
    "propellant": Propellant,
    "config":     Config,         # 생략 가능
}
```

- 값의 타입은 파이썬 `int` / `float` / `bool` / `str`이다. numpy 스칼라도 받는다.
- 단위는 SI다. 예외는 각도(deg), 몰질량(g/mol), `burnoutThrustThres`(%) 셋뿐이다.
- 표의 "범위"는 양 끝 값을 포함한다.

## 2. Grain

```python
{"type": "<타입 이름>", "properties": {...}}
```

`type`은 아래 11개 문자열 중 하나다 (대소문자·공백까지 일치해야 한다).

### 공통 속성

| 키 | 타입 | 단위 | 범위 | 의미 |
|---|---|---|---|---|
| `diameter` | float | m | 0 ~ 6.6 | 그레인 외경 |
| `length` | float | m | 0 ~ 24.6 | 그레인 길이 |
| `inhibitedEnds` | str | - | `"Neither"`, `"Top"`, `"Bottom"`, `"Both"` | 연소가 억제된 단면. Top은 앞쪽, Bottom은 노즐 쪽. **End Burner에는 이 키가 없다** |

### 타입별 속성

길이는 전부 m, 범위는 따로 적지 않으면 0 ~ 6.6이다.

| type | 키 | 타입 | 의미 |
|---|---|---|---|
| `BATES` | `coreDiameter` | float (0 ~ 5) | 원형 코어 직경 |
| `End Burner` | (없음) | | 단면 연소. 반드시 첫 번째 그레인 |
| `Conical` | `forwardCoreDiameter` | float | 앞쪽 코어 직경 |
| | `aftCoreDiameter` | float | 노즐 쪽 코어 직경 |
| `Rod and Tube` | `coreDiameter` | float | 바깥 튜브의 코어 직경 |
| | `rodDiameter` | float | 중심 봉(추진제) 직경 |
| | `supportDiameter` | float | 봉 지지대 직경 |
| `Finocyl` | `coreDiameter` | float | 원형 코어 직경 |
| | `numFins` | int (0 ~ 64) | 핀 개수 |
| | `finWidth` | float | 핀 폭 |
| | `finLength` | float | 핀 길이 (코어 가장자리부터) |
| | `invertedFins` | bool | True면 핀이 코어 안쪽으로 돌출 |
| `Star Grain` | `numPoints` | int (0 ~ 64) | 별 꼭짓점 개수 |
| | `pointLength` | float | 중심에서 꼭짓점 끝까지의 거리 |
| | `pointWidth` | float | 꼭짓점의 중심 쪽 폭 (끝으로 갈수록 0으로 좁아지는 삼각형) |
| `Moon Burner` | `coreDiameter` | float | 코어 직경 |
| | `coreOffset` | float | 중심에서 코어 중심까지 거리 |
| `X Core` | `slotWidth` | float | 슬롯 폭 |
| | `slotLength` | float | 중심에서 슬롯 끝까지의 거리 (십자 모양 슬롯의 팔 길이) |
| `C Grain` | `slotWidth` | float | 슬롯 폭 |
| | `slotOffset` | float (-6.6 ~ 6.6) | 슬롯 안쪽 끝의 위치 (중심 기준). 슬롯은 여기서 외벽까지 뚫린다 |
| `D Grain` | `slotOffset` | float (-6.6 ~ 6.6) | 평면 절단 위치 (중심 기준). 이 위치 바깥쪽이 전부 빈 공간 |
| `Custom Grain` | `points` | list | 코어 단면 폴리곤 리스트 |
| | `dxfUnit` | str | `points` 좌표의 단위: `"m"`, `"cm"`, `"mm"`, `"in"`, `"ft"` |

`points` 형식: `[polygon, ...]`, 각 polygon은 `[[x, y], [x, y], ...]` (점 3개 이상).
좌표 원점은 그레인 중심이고, 폴리곤 내부가 빈 공간(코어)이다.

### 형상 제약

아래를 어기면 시뮬레이션하지 않고 실패(`ok=False`)를 반환한다.

| 대상 | 조건 |
|---|---|
| 전 타입 | `diameter > 0`, `length > 0` |
| 모터 | 그레인 1개 이상. End Burner는 첫 번째 위치에만 |
| BATES, Rod and Tube | `0 < coreDiameter < diameter` |
| Rod and Tube | `rodDiameter < coreDiameter` |
| Conical | `forwardCoreDiameter ≠ aftCoreDiameter`, 둘 다 `≤ diameter` |
| Finocyl | `0 < coreDiameter < diameter`, `finWidth > 0`, `finLength > 0`. `invertedFins=True`면 핀끼리 닿거나 코어 밖으로 나가면 안 됨 |
| Star Grain | `numPoints > 0`, `pointLength > 0`, `pointWidth > 0` |
| Moon Burner | `0 < coreDiameter < diameter` |
| X Core | `slotWidth > 0`, `slotLength > 0` |
| D Grain | `-diameter/2 ≤ slotOffset ≤ diameter/2` |

코어·핀·슬롯이 외경 밖으로 나가는 경우 등은 대부분 실패가 아니라 Warning으로만 표시되고 시뮬레이션은 진행된다.
물리적으로 의미 있는 형상인지는 입력을 만드는 쪽에서 보장해야 한다.

## 3. Nozzle

| 키 | 타입 | 단위 | 범위 | 의미 |
|---|---|---|---|---|
| `throat` | float | m | 0 ~ 6.6 | 목 직경 |
| `exit` | float | m | 0 ~ 6.6 | 출구 직경 |
| `efficiency` | float | - | 0 ~ 2 | 노즐 효율 |
| `divAngle` | float | deg | 0 ~ 90 | 확산 반각 |
| `convAngle` | float | deg | 0 ~ 90 | 수렴 반각 |
| `throatLength` | float | m | 0 ~ 2.46 | 목 길이 |
| `slagCoeff` | float | m·Pa/s | 0 ~ 1e6 | 슬래그 퇴적 계수 |
| `erosionCoeff` | float | m/(s·Pa) | 0 ~ 1e6 | 목 침식 계수 |

제약: `throat > 0`, `exit ≥ throat`, `efficiency > 0`.

## 4. Propellant

| 키 | 타입 | 단위 | 범위 | 의미 |
|---|---|---|---|---|
| `name` | str | - | - | 추진제 이름 |
| `density` | float | kg/m³ | 1 ~ 10000 | 밀도 |
| `tabs` | list[Tab] | - | 1개 이상 | 압력 구간별 연소 특성 |

Tab:

| 키 | 타입 | 단위 | 범위 | 의미 |
|---|---|---|---|---|
| `minPressure` | float | Pa | 0 ~ 7e7 | 구간 시작 압력 |
| `maxPressure` | float | Pa | 0 ~ 7e7 | 구간 끝 압력 |
| `a` | float | m/(s·Paⁿ) | 1e-8 ~ 2 | 연소율 계수 (r = a·Pⁿ, P는 Pa) |
| `n` | float | - | -0.99 ~ 0.99 | 연소율 지수 |
| `k` | float | - | 1.000001 ~ 10 | 비열비 |
| `t` | float | K | 1 ~ 10000 | 연소 온도 |
| `m` | float | g/mol | 1e-6 ~ 100 | 배기가스 몰질량 |

제약: 각 tab은 `minPressure < maxPressure`이고 tab끼리 구간이 겹치면 안 된다.
propellant를 주는 경우 위 키가 전부 있어야 한다 (부분 입력 불가).

## 5. Config

전부 생략 가능하며, 생략하면 기본값(openMotor GUI 기본값)을 쓴다.

| 키 | 타입 | 단위 | 범위 | 기본값 | 의미 |
|---|---|---|---|---|---|
| `timestep` | float | s | 0.0001 ~ 0.1 | 0.03 | 시간 간격 |
| `mapDim` | int | px | 250 ~ 2000 | 750 | FMM 그레인의 단면 격자 해상도 |
| `ambPressure` | float | Pa | 0.0001 ~ 102000 | 101325 | 대기압 |
| `burnoutWebThres` | float | m | 2.54e-5 ~ 3.175e-3 | 2.54e-5 | 이 두께 이하면 연소 종료로 판정 |
| `burnoutThrustThres` | float | % | 0.01 ~ 10 | 0.1 | 추력이 최대 추력의 이 비율 이하면 종료 |
| `maxPressure` | float | Pa | 0 ~ 7e7 | 10342500 | 초과 시 Warning |
| `maxMassFlux` | float | kg/(m²·s) | 0 ~ 1e4 | 1406.47 | 초과 시 Warning |
| `maxMachNumber` | float | - | 0 ~ 100 | 0.7 | 초과 시 Warning |
| `minPortThroat` | float | - | 1 ~ 4 | 2 | port/throat 면적비가 미달이면 Warning |
| `sepPressureRatio` | float | - | 0.001 ~ 1 | 0.4 | 유동 박리 판정 압력비 |
| `flowSeparationWarnPercent` | float | - | 0 ~ 1 | 0.05 | 박리 Warning을 내는 시간 비율 |

## 6. 부분 입력 규칙

`simulate(spec, base)`에서 빠진 값은 `spec` → `base` → 기본값 순으로 채운다. `base`도 dict 또는 `.ric` 경로다.

| 섹션 | 병합 방식 | `spec`, `base` 어디에도 없을 때 |
|---|---|---|
| `nozzle` | 키 단위로 덮어씀 | 0 (→ 제약 위반으로 실패) |
| `config` | 키 단위로 덮어씀 | 위 표의 기본값 |
| `propellant` | `name`, `density`, `tabs` 단위로 덮어씀 (`tabs`는 통째로) | 추진제 없음 (→ 실패) |
| `grains` | 리스트를 통째로 교체 | 그레인 없음 (→ 실패) |

그레인 하나 안에서 빠진 속성은 0 / `"Neither"` / `False`가 된다. 대부분 제약 위반이 되므로 그레인 속성은 전부 주는 것을 원칙으로 한다.

## 7. 거부되는 입력

아래는 시뮬레이션 없이 `ok=False`, `failure_reason="invalid input: ..."`으로 반환된다.

- 정의되지 않은 키 (섹션 이름, 속성 이름 오타 포함)
- 타입 불일치 (숫자 자리에 문자열·bool, int 자리에 소수, NaN·inf)
- 범위 밖의 값. `simulate(..., on_out_of_range="clip")`이면 실패 대신 경계값으로 잘라 사용한다
- 목록에 없는 enum 값이나 그레인 타입
- 읽을 수 없는 `.ric` 파일

## 8. 예시

```python
spec = {
    "grains": [
        {"type": "BATES",
         "properties": {"diameter": 0.05, "length": 0.1, "coreDiameter": 0.02, "inhibitedEnds": "Neither"}},
        {"type": "Finocyl",
         "properties": {"diameter": 0.05, "length": 0.1, "coreDiameter": 0.0127, "inhibitedEnds": "Neither",
                        "numFins": 4, "finWidth": 0.004, "finLength": 0.008, "invertedFins": False}},
    ],
    "nozzle": {"throat": 0.008, "exit": 0.02, "efficiency": 0.9, "divAngle": 15, "convAngle": 45,
               "throatLength": 0.002, "slagCoeff": 0, "erosionCoeff": 0},
    "propellant": {"name": "MIT - Cherry Limeade", "density": 1670,
                   "tabs": [{"minPressure": 0, "maxPressure": 6.895e6, "a": 3.517e-5, "n": 0.3273,
                             "k": 1.21, "t": 2800, "m": 23.67}]},
    "config": {"mapDim": 500},
}
```

노즐·추진제·설정을 기준 파일로 고정하고 그레인만 바꾸는 경우:

```python
simulate({"grains": [...]}, base="test1.ric")
```

타입별 유효한 예시는 `srm_sim.example_motor("<타입 이름>")`으로 얻을 수 있다.
