import unittest

import numpy as np

from scripts.generate_curve import generate_curve


class CurveTest(unittest.TestCase):
    def test_resolution_preserves_values_and_extrema(self):
        for seed in range(100):
            x, y = generate_curve(seed, 101)
            self.assertEqual((x[0], x[-1], y.max()), (0, 1, 1))
            self.assertTrue(np.all(y >= 0))
            for points in (201, 301):
                xx, yy = generate_curve(seed, points)
                stride = (points - 1) // 100
                np.testing.assert_allclose(xx[::stride], x)
                np.testing.assert_allclose(yy[::stride], y)

    def test_seed_reproduces_default_sampling(self):
        for seed in range(10):
            x, y = generate_curve(seed)
            xx, yy = generate_curve(seed)
            np.testing.assert_array_equal(xx, x)
            np.testing.assert_array_equal(yy, y)

    def test_unsupported_grid(self):
        with self.assertRaises(ValueError):
            generate_curve(0, 100)
