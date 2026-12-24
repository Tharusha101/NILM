import unittest
import numpy as np

from experiments.temporal import inputs, layout, objective


class TemporalTests(unittest.TestCase):
    def test_patches_are_offset_invariant(self):
        t = np.arange(4800)/4000
        x = np.sin(2*np.pi*50*t)[None,:]
        np.testing.assert_allclose(inputs(x), inputs(x+2), atol=1e-12)
        self.assertEqual(inputs(x).shape, (1,60,18))

    def test_conv_gradient(self):
        rng = np.random.default_rng(7)
        x = rng.normal(size=(4,60,18))
        labels = np.eye(3)[[0,0,1,2]]
        w = np.array([.5,.5,1.,2.])
        p = rng.normal(0,.1,layout(3))
        loss, grad = objective(p,x,labels,w)
        self.assertTrue(np.isfinite(loss))
        for idx in [0,87,215,220,240,-1]:
            change = np.zeros_like(p)
            change[idx] = 1e-5
            diff = objective(p+change,x,labels,w)[0] - objective(p-change,x,labels,w)[0]
            self.assertAlmostEqual(grad[idx], diff/2e-5, places=7)
