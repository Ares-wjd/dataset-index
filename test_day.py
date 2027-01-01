"""수집 시계의 계산을 가짜 시각으로 확인한다. 밖으로 나가지 않는다."""
import re
import unittest
from datetime import timedelta

import clock
import day
from test_clock import kst


class Day(unittest.TestCase):
    def test_only_weekday_mornings(self):
        for at, go in (("2027-01-04T08:36", True), ("2027-01-04T11:59", True), ("2027-01-04T12:00", False),
                       ("2027-01-04T20:30", False), ("2027-01-02T08:36", False), ("2027-01-03T08:36", False)):
            self.assertEqual(day.goes(kst(at)), go, at)

    def test_wakes_just_after_each_time(self):
        start = kst("2027-01-04T08:36")
        for slot, minutes in day.WAITS.items():
            woke = start + timedelta(minutes=minutes, seconds=40)
            sent = woke + timedelta(seconds=day.check(slot, int(start.timestamp()), woke))
            self.assertTrue(timedelta(minutes=1) <= sent - day.at(start, slot) <= timedelta(minutes=2), slot)

    def test_late_ones(self):
        start = kst("2027-01-04T09:20")
        self.assertIsNone(day.check("10:15", int(start.timestamp()), start + timedelta(minutes=100)))
        late = start + timedelta(minutes=705)
        self.assertEqual(day.check("20:20", int(start.timestamp()), late), 0)      # 저녁 것은 늦어도 보낸다

    def test_missing_timer(self):
        start = kst("2027-01-04T08:36")
        with self.assertRaises(clock.Stop):
            day.check("10:15", int(start.timestamp()), start + timedelta(minutes=1))

    def test_settings_match_the_workflow(self):
        with open(".github/workflows/collect.yml", encoding="utf-8") as f:
            text = f.read()
        found = re.findall(r'slot: "([\d:]+)", timer: collect-(\d+)}\s+# wait timer (\d+)분', text)
        self.assertEqual({s: int(m) for s, _, m in found}, day.WAITS)
        self.assertTrue(all(s.replace(":", "") == name for s, name, _ in found))
        self.assertEqual((text.count("secrets."), text.count("vars.COLLECT == 'on'")), (1, 2))
        with open("README.md", encoding="utf-8") as f:
            readme = f.read()
        for s, name, m in found:
            self.assertIn(f"`collect-{name}` {m}분", readme)

    def test_sends_the_part(self):
        seen = []
        clock.start_target("key", lambda *a: seen.append(a) or {"default_branch": "b"}, day.WORKFLOW, {"part": "evening"})
        self.assertEqual(seen[1][1:], ("/repos/Ares-wjd/dataset/actions/workflows/collect.yml/dispatches", "key",
                                       {"ref": "b", "inputs": {"part": "evening"}}))


if __name__ == "__main__":
    unittest.main()
