import unittest
import numpy as np
from gymnasium.utils.env_checker import check_env
from sim import Elevator, nearest, metrics, CFG, demand, SCENES


class Simulation(unittest.TestCase):
    def test_api_and_empty(self):
        check_env(Elevator(), skip_render_check=True)
        e = Elevator()
        e.reset(options={"rows":[]})
        _, r, done, _, _ = e.step([5,5])
        self.assertTrue(done)
        self.assertEqual((r,metrics(e)["gini"],metrics(e)["mean"]), (0,0,0))

    def test_clock_and_mandatory_drop(self):
        e = Elevator(3, dict(CFG, threshold=1))
        e.reset(options={"rows":[(0,0,1,3)]})
        rewards = [e.step(action)[1] for action in ([1,4],[1,4],[0,4],[0,4],[0,4])]
        self.assertEqual(rewards, [-5,0,0,0,0])
        self.assertEqual((e.board[0],e.drop[0],metrics(e)["p95"]), (2,8,2))

    def test_capacity_and_simultaneous_service(self):
        e = Elevator(cfg=dict(CFG,initial=[0,0],capacity=1))
        e.reset(options={"rows":[(i,0,0,4) for i in range(3)]})
        e.step([5,5])
        self.assertEqual((e.riders,e.queue), ([[0],[1]],[2]))
        e.reset(options={"rows":[]})
        self.assertEqual((e.t,e.distance,e.riders,e.board), (0,0,[[],[]],{}))

    def test_seed_and_hidden_destinations(self):
        e = Elevator()
        obs,_ = e.reset(seed=22)
        rows = e.rows.copy()
        self.assertTrue(np.array_equal(obs,e.reset(seed=22)[0]))
        self.assertEqual(rows,e.rows)
        first = e.reset(options={"rows":[(0,0,0,1),(1,4,1,0)]})[0]
        other = e.reset(options={"rows":[(0,0,0,4),(1,8,3,1)]})[0]
        self.assertTrue(np.array_equal(first,other))

    def test_dispatch_and_integral(self):
        for scene in SCENES:
            e = Elevator()
            e.reset(options={"rows":demand(scene,14)})
            total = 0
            while True:
                _,r,done,cut,_ = e.step(nearest(e))
                total -= r
                if done or cut:
                    break
            self.assertTrue(done)
            self.assertEqual(total,sum(e.board[p]-row[1] for p,row in enumerate(e.rows)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
