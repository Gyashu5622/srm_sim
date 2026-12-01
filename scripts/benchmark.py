"""시뮬레이션 1회 소요 시간을 그레인 타입 x mapDim별로 측정한다.

사용: python scripts/benchmark.py [--grains 1] [--repeat 3]
"""

import argparse
import platform

from srm_sim import example_motor, simulate

TYPES = ["BATES", "Finocyl", "Star Grain", "Custom Grain"]
MAP_DIMS = [250, 500, 750, 1000, 1500, 2000]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--grains", type=int, default=1, help="모터의 그레인 수")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()

    print("{} / Python {} / 그레인 {}개, {}회 중 최소값 [s]".format(
        platform.platform(), platform.python_version(), args.grains, args.repeat))
    print("{:<14}".format("type") + "".join("{:>9}".format(dim) for dim in MAP_DIMS))
    for grainType in TYPES:
        row = "{:<14}".format(grainType)
        for mapDim in MAP_DIMS:
            spec = example_motor(grainType, args.grains)
            spec["config"] = {"mapDim": mapDim}
            times = []
            for _ in range(args.repeat):
                result = simulate(spec)
                assert result.ok, result.failure_reason
                times.append(result.elapsed)
            row += "{:>9.3f}".format(min(times))
        print(row, flush=True)


if __name__ == "__main__":
    main()
