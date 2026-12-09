# srm_sim

openMotor **0.6.2**의 `motorlib`을 import해서 쓰는 고체 로켓 모터 시뮬레이터 래퍼.
강화학습용으로 dict/.ric 입력, 구조화된 결과, 배치 실행, 리샘플링을 제공한다.
openMotor 소스는 수정하지 않으며 GUI 코드(`uilib`)에 의존하지 않는다.

## 합성 목표 곡선 생성

처음 실행하는 팀원은 [합성 곡선 생성과 평가 사용 설명서](docs/SYNTHETIC_CURVES_KO.md)에서 Windows 설치, CSV 각 열의 뜻, 시드 42의 순위 계산 예시를 확인할 수 있다.

합성 목표 곡선 CSV만 필요하면 NumPy가 있는 환경에서 아래 명령을 실행한다.

```powershell
python scripts/generate_curve.py --seed 42 --points 201 --out target.csv
```

`time`은 0~1 진행률, `value`는 최댓값이 1인 상대 높이다. 같은 시드에서 점 수를
101·201·301로 바꾸면 같은 함수를 다른 밀도로 기록한다. 점 수를 생략하면 세 값
중 하나를 선택한다. 수평선 또는 3~6개 구간을 연결한 합성 함수가 생성된다.

기본값 `--width-mode varied`에서는 구간 수를 뽑은 뒤 각 구간에 전체 길이의
6%를 배정하고, 남은 길이를 2% 단위로 나눈 모든 순서 있는 조합 중 하나를
균등하게 뽑는다. 이전 버전의 시드로 같은 CSV를 재현하려면
`--width-mode balanced`를 지정한다. 근사 비교 스크립트의 후보는 등간격 직선이다.

`python scripts/compare_curve_fits.py target.csv`로 3~6구간 후보의 점수를 계산한다.
최대 오차 5%, 평균 절대 오차 2%를 모두 만족한 후보에 순위 우선권을 준다.
각 오차를 해당 허용치로 나눈 값의 평균이 `error`이고, 두 비율 중 큰 값이
1을 넘은 양이 `excess`다(경계 허용 오차 안에서 통과하면 0).
`adjusted_cost = (error + excess) × (1 + rho × (구간 수 − 3) / 3)`가 낮은
순서로 같은 통과 상태 안에서 비교한다. 동점은 구간 수가 적은 후보를 우선한다.
`rank=1`이 선택된 후보이고 `cost`는 기존 방식과 비교하기 위한 값이다.

### 생성부터 순위 확인까지 (PowerShell)

저장소 루트에서 실행한다. 아래 예제는 시드 42의 목표를 생성한 뒤, 같은 CSV로
네 후보를 평가한다. `segments`는 근사에 사용한 **직선 구간 수**다.

```powershell
python scripts/generate_curve.py --seed 42 --points 201 --width-mode varied --out target-42.csv
python scripts/compare_curve_fits.py target-42.csv --rho 0.05 | ConvertFrom-Csv |
    Sort-Object { [int]$_.rank } | Format-Table rank,segments,max_error,mae,passed
```

| 순위 | 직선 구간 수 | 최대 오차 | 평균 절대 오차 | 통과 |
|---:|---:|---:|---:|:---:|
| 1 | 5 | 41.07% | 16.06% | 아니오 |
| 2 | 4 | 43.80% | 14.93% | 아니오 |
| 3 | 6 | 76.75% | 21.08% | 아니오 |
| 4 | 3 | 78.72% | 24.43% | 아니오 |

5구간 후보는 4구간보다 평균 오차가 컸지만, 최대 오차가 줄어 최종 비용이
16.14에서 15.85로 낮아졌다. 이 사례에서는 1위도 두 허용 기준을 초과한다.

### 팀원이 결과를 재현하고 읽는 방법

이 예제의 질문은 “같은 목표를 몇 개의 직선으로 얼마나 가깝게 표현할 수 있는가?”이다.
생성기에 쓰인 구간과 평가기의 직선 구간은 역할이 다르다. 예를 들어 시드 42의
`varied` 목표는 길이가 62%, 12%, 26%인 세 구간으로 생성된다. 평가기는 목표의
경계 위치를 모르는 상태에서 등간격 절점을 정하고, 그 위치의 목표 높이를 직선으로
연결한다. 따라서 3구간으로 생성한 목표에서 5구간 근사가 1위일 수 있다.
표의 구간 수는 함수 표현의 복잡도를 뜻한다. 이 예제에서 측정한 값은 합성 곡선의 근사 오차다.

| 확인할 값 | 읽는 방법 |
|---|---|
| `max_error` | 목표와 후보를 각각 정규화한 뒤 같은 진행률에서 비교한 최대 높이 차이. 0.05는 정규화 높이의 5%에 해당한다. |
| `mae` | 전체 진행률에 걸친 절대 높이 차이의 면적. 짧은 구간에 점이 몰려도 그 구간의 실제 길이만큼 반영한다. |
| `passed`, `rank` | 먼저 두 허용 기준을 모두 만족하는지 보고, 같은 통과 상태에서 순위를 읽는다. |
| `--rho` | 복잡도에 붙는 할증률. 0이면 할증이 없고, 0.05이면 3구간의 배율은 1, 6구간의 배율은 1.05이다. |

두 팀원이 결과를 비교할 때는 코드 커밋, 시드, 점 수, `width-mode`, `rho`를
함께 기록한다. 그래프 생성과 순위 계산만 확인하려면 Python 3.10 이상과 NumPy가
있는 환경에서 아래 명령을 실행한다.

```powershell
python -m unittest tests.test_generate_curve tests.test_compare_curve_fits
```

## 설치

Python 3.10 이상. 저장소 루트에서 실행한다.
openMotor 소스는 이 저장소에 포함돼 있지 않으므로(`.gitignore`) 먼저 루트에 clone한다.

```bash
git clone https://github.com/reilleya/openMotor.git
git -C openMotor checkout dcc7fd6     # 검증에 사용한 커밋 (v0.6.2 + 1)

conda activate env_openMotor
pip install -e ./openMotor      # motorlib, mathlib + Cython 확장 빌드
pip install -e .                # srm_sim
pip install pytest              # 테스트용
python -m pytest                # 설치 확인 (약 20초)
```

- **Windows**: Cython 확장 빌드에 MSVC(Visual Studio Build Tools의 "C++ 빌드 도구")가 필요하다.
  env_openMotor(Python 3.10.22)에서 위 절차와 테스트 52개 통과를 확인했다.
- **Linux**: C 컴파일러와 Python 헤더가 필요하다 (`sudo apt install build-essential python3-dev`, conda라면 보통 그대로 된다).
  **Linux에서는 아직 실행해 보지 못했다.** 서버에서 위 명령과 `python -m pytest`를 한 번 돌려 확인할 것.
- `pip install -e ./openMotor`는 GUI용 의존성(PyQt6, matplotlib 등)도 함께 설치한다.
  GUI가 필요 없는 서버에서는 아래처럼 최소 의존성만 설치할 수 있다.

  ```bash
  pip install numpy scipy scikit-fmm scikit-image PyYAML
  pip install -e ./openMotor --no-deps
  pip install -e .
  ```

`import srm_sim` 시 설치된 openMotor 버전이 0.6.2가 아니거나 pip로 설치돼 있지 않으면 경고가 나온다.

## 사용법

```python
from srm_sim import simulate, example_motor

res = simulate("test1.ric")                       # .ric 파일
res = simulate(example_motor("Finocyl"))          # dict
res = simulate({"nozzle": {"throat": 0.011}}, base="test1.ric")   # 일부만 바꾸기

res.ok               # 성공 여부 (끝까지 돌았고 Error alert 없음)
res.failure_reason   # 실패 원인 문자열, 성공이면 None
res.summary          # impulse, burnTime, averageForce, maxForce, averagePressure, maxPressure,
                     # designation, isp, initialKn, peakKn, propellantMass, portRatio, peakMassFlux ...
res.channels         # numpy 배열 dict: time, kn, pressure, force, volumeLoading, exitPressure, dThroat (T,)
                     #                  mass, massFlow, massFlux, regression, web, machNumber (T, 그레인 수)
res.alerts           # [Alert(level, type, description, location)] - openMotor alert 그대로
res.motor            # 기본값까지 채워진 실제 입력 dict
```

`simulate`는 예외를 던지지 않는다. 잘못된 입력, openMotor 에러, 내부 예외, 스텝/시간 초과
(`max_steps`, `max_time`) 모두 `ok=False`와 `failure_reason`으로 돌아온다.

### 입력 형식

단위는 전부 SI (openMotor 내부 단위). 예외: 각도는 deg, 몰질량 `m`은 g/mol, `burnoutThrustThres`는 %.

```python
{
  "grains": [{"type": "BATES", "properties": {"diameter": 0.05, "length": 0.1,
                                              "coreDiameter": 0.02, "inhibitedEnds": "Neither"}}],
  "nozzle": {"throat": 0.008, "exit": 0.02, "efficiency": 0.9, "divAngle": 15, "convAngle": 45,
             "throatLength": 0.002, "slagCoeff": 0, "erosionCoeff": 0},
  "propellant": {"name": "...", "density": 1670,
                 "tabs": [{"a": 3.5e-5, "n": 0.33, "k": 1.21, "m": 23.67, "t": 2800,
                           "minPressure": 0, "maxPressure": 6.895e6}]},
  "config": {"timestep": 0.03, "mapDim": 750},
}
```

- 빠진 값은 `spec` → `base` → 기본값 순으로 채운다. `config` 기본값은 openMotor GUI 기본값이고,
  그레인·노즐 속성 기본값은 motorlib 기본값(대부분 0)이다.
- `grains`는 리스트 전체가 교체된다. `propellant`는 name, density, tabs의 모든 값이 있어야 한다.
- 속성 이름·범위는 motorlib 클래스에서 읽는다. `describe_schema()`로 전체 목록(종류, 단위, 범위, enum 값, 기본값)을 볼 수 있다.
- 모르는 키, 잘못된 타입, 범위 밖 값은 실패로 반환한다 (motorlib은 이런 값을 조용히 무시한다).
  `simulate(spec, on_out_of_range="clip")`이면 범위 밖 값을 경계로 잘라 사용한다.

### 배치 실행과 리샘플링

```python
import numpy as np
from srm_sim import simulate_batch, make_pool, resample, resample_batch

if __name__ == "__main__":                      # Windows에서는 이 가드가 필수
    results = simulate_batch(specs, n_workers=8)          # 입력 순서대로 SimResult 리스트

    with make_pool(8) as pool:                            # 풀을 여러 배치에 재사용 (프로세스 기동 비용 절약)
        for specs in batches:
            results = simulate_batch(specs, pool=pool)

    grid = np.linspace(0, 5, 128)
    thrust = resample(results[0], grid)                   # (128,), 연소 종료 후와 실패 결과는 0
    thrusts = resample_batch(results, grid, "force")      # (N, 128)
```

### .ric 저장/불러오기

```python
from srm_sim import save_ric, load_ric
save_ric("out.ric", spec, base="test1.ric")   # 기본값을 채워 저장, 입력이 잘못됐으면 ValueError
motor = load_ric("out.ric")                   # 완전한 motor dict (0.3.0 이후 구버전 파일도 읽음)
```

저장 파일을 GUI에서 여는 방법:

1. `python openMotor/main.py`로 openMotor를 실행한다.
2. File → Open에서 저장한 `.ric`를 선택한다. 추진제가 라이브러리에 없으면 추가한다는 안내가 한 번 뜬다.
3. Run Simulation을 눌러 `res.summary` 값과 비교한다.

테스트 `test_saved_ric_loads_with_openmotor_gui_loader`가 GUI와 같은 로더(`uilib.fileIO.loadFile`)로 저장 파일을 읽어 검증한다.

## 새 그레인 타입 추가

motorlib을 고치지 않고 `FmmGrain`을 상속해 `generateCoreMap()`만 구현한 뒤 등록한다.
등록하면 스키마·검증·시뮬레이션에 자동으로 포함된다. 극좌표 `r(θ)` 코어 예시는 `tests/dummy_grain.py` 참고.

```python
# my_grains.py
from motorlib.grain import FmmGrain
from motorlib.properties import FloatProperty
from srm_sim import register_grain_type

class PolarGrain(FmmGrain):
    geomName = "Polar"
    def __init__(self):
        super().__init__()
        self.props["coreRadius"] = FloatProperty("Core radius", "m", 0, 1)
    def generateCoreMap(self):
        # self.mapX, self.mapY: [-1, 1]로 정규화된 좌표. 코어(빈 공간)를 0으로 표시
        r = self.normalize(self.props["coreRadius"].getValue())
        self.coreMap[self.mapX**2 + self.mapY**2 < r**2] = 0

register_grain_type(PolarGrain)
```

배치 실행 시에는 워커 프로세스에서도 등록되도록 모듈 이름을 넘긴다: `simulate_batch(specs, plugins=["my_grains"])`.
커스텀 타입이 들어간 `.ric`는 openMotor GUI에서 열 수 없다 (GUI가 그 타입을 모름).

## 검증 결과 (Windows, env_openMotor)

- `test1.ric`: 원본(inhibitedEnds=Both) 1276.9 Ns / 1.41 s, Neither로 바꾸면 1290.2 Ns / 1.38 s (K915).
- openMotor 회귀 테스트 모터 14개: 기록된 통계 대비 연소 시간·ISP·추진제 질량 오차 0.6% 이내.
- 11개 그레인 타입 예시 전부 성공, 잘못된 입력 15종은 실패 결과 반환.

### 시뮬레이션 1회 소요 시간 [s]

그레인 1개짜리 모터, `python scripts/benchmark.py` 결과.

| type         | mapDim 250 | 500   | 750   | 1000  | 1500  | 2000   |
|--------------|-----------:|------:|------:|------:|------:|-------:|
| BATES (해석식) | 0.027    | 0.025 | 0.025 | 0.024 | 0.026 | 0.026  |
| Finocyl      | 0.066      | 0.272 | 1.206 | 2.375 | 6.746 | 14.282 |
| Star Grain   | 0.110      | 0.363 | 1.202 | 2.578 | 7.404 | 15.769 |
| Custom Grain | 0.112      | 0.277 | 1.039 | 2.401 | 6.913 | 16.307 |

FMM 그레인은 시간이 대략 mapDim²~³에 비례하고, 그레인마다 따로 계산하므로 그레인 수에도 비례한다
(같은 그레인 4개면 약 4배). 해석식 그레인(BATES, End Burner, Rod and Tube, Conical)은 mapDim과 무관하다.
