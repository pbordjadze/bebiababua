import unittest
from unittest import mock

import helpers  # noqa: F401  first: points babua at a scratch dir

import babua_lib as B  # noqa: E402
import memguard as M  # noqa: E402


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.guard, self.ran, self.told = M.Guard(), [], []
        for target, name, new in (
                (B, "run", lambda cmd, timeout=30: self.ran.append(" ".join(cmd)) or (0, "")),
                (B, "queue_notify", lambda cfg, title, *a: self.told.append(title)),
                (M.V, "find_pid", lambda comm: 42)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    def look(self, free, kodi, now=0):
        with mock.patch.object(M.V, "mem_available_mb", lambda: free), \
                mock.patch.object(M.V, "proc_usage", lambda pid: kodi and (kodi, 0)):
            return self.guard.check(now)

    def test_normal_use_is_left_alone(self):
        for free, kodi in ((530, 148), (300, 600), (100, 148), (None, 600), (100, None)):
            self.assertIsNone(self.look(free, kodi))
        self.assertEqual(self.ran, [])

    def test_kills_then_stops_the_third_time(self):
        self.assertEqual([self.look(250, 450, t) for t in (0, 60, 120)], ["killed", "killed", "stopped"])
        self.assertEqual(self.ran, ["systemctl kill --signal=KILL kodi"] * 3 + ["systemctl stop kodi"])
        self.assertEqual(self.told, ["Kodi restarted: out of memory", "Kodi stopped: out of memory"])

    def test_keeps_retrying_without_repeating_itself(self):
        got = [self.look(250, 450, t) for t in [0, 40, 80, *range(980, 5 * 3600, 900)]]
        self.assertEqual(set(got[2:4]), {"stopped"})
        self.assertEqual(len(self.told), 2)
        self.look(250, 450, 6 * 3600 + 900)
        self.assertGreater(len(self.told), 2)

    def test_kills_far_apart_never_stop_it(self):
        self.assertEqual([self.look(250, 450, t) for t in (0, 1700, 3600, 5500)], ["killed"] * 4)

    def test_a_failing_alert_does_not_stop_the_guard(self):
        with mock.patch.object(B, "queue_notify", side_effect=RuntimeError):
            self.assertEqual(self.look(250, 450), "killed")


if __name__ == "__main__":
    unittest.main()
