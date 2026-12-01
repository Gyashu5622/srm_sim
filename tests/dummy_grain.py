"""테스트용 커스텀 그레인: r(theta) = r0 * (1 + amp * cos(n * theta)) 코어. 등록 경로 검증용."""

import numpy as np
from motorlib.grain import FmmGrain
from motorlib.properties import FloatProperty, IntProperty

from srm_sim import register_grain_type


class PolarTestGrain(FmmGrain):
    geomName = "Polar Test"

    def __init__(self):
        super().__init__()
        self.props["coreRadius"] = FloatProperty("Mean core radius", "m", 0, 1)
        self.props["amplitude"] = FloatProperty("Relative amplitude", "", 0, 0.9)
        self.props["lobes"] = IntProperty("Number of lobes", "", 1, 16)

    def generateCoreMap(self):
        theta = np.arctan2(self.mapY, self.mapX)
        radius = self.normalize(self.props["coreRadius"].getValue()) * (
            1 + self.props["amplitude"].getValue() * np.cos(self.props["lobes"].getValue() * theta)
        )
        self.coreMap[self.mapX**2 + self.mapY**2 < radius**2] = 0


register_grain_type(PolarTestGrain)
