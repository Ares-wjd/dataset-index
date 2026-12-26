"""시계의 계산과 순서를 가짜 시각과 가짜 GitHub로 확인한다. 밖으로 나가지 않는다."""
import io
import json
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone

import clock


def kst(text):
    return datetime.fromisoformat(text).replace(tzinfo=clock.KST)


def follow(start, days, overhead=1.5, extra=lambda n: 0):
    """고리를 따라가며 실행을 보낸 때를 모은다. overhead는 실행마다 드는 분, extra는 그 밖의 지연."""
    now, sent, runs = kst(start), [], 0
    end = now + timedelta(days=days)
    while now < end:
        now += timedelta(minutes=overhead)
        p = clock.plan(now)
        now += timedelta(minutes=p["minutes"] + overhead + extra(runs))
        clock.check_waited(p, now)
        runs += 1
        if p["kind"] != "hour":
            target = datetime.fromtimestamp(p["target"], clock.KST)
            now = max(now, target)
            if now - target <= timedelta(minutes=clock.TOO_LATE):
                sent.append(now)
    return sent, runs


class Plan(unittest.TestCase):
    def test_kinds(self):
        for at, kind in (("2027-01-01T08:36", "day"), ("2027-01-01T08:47", "day"), ("2027-01-01T08:48", "hour"),
                         ("2027-01-01T12:16", "hour"), ("2027-01-02T07:19", "hour"), ("2027-01-02T07:20", "soon"),
                         ("2027-01-02T08:34", "soon"), ("2027-01-02T08:35", "day")):
            self.assertEqual(clock.plan(kst(at))["kind"], kind, at)

    def test_wakes_about_0820(self):
        p = clock.plan(kst("2027-01-01T08:36"))
        self.assertEqual(datetime.fromtimestamp(p["started"] + 60 * p["minutes"], clock.KST), kst("2027-01-02T08:21"))
        self.assertEqual(p["target"], int(kst("2027-01-02T08:35").timestamp()))

    def test_never_drifts(self):
        for start in ("2027-01-01T08:35:20", "2027-01-01T12:16", "2027-01-01T23:17", "2027-01-01T03:00", "2027-01-01T08:10"):
            sent, _ = follow(start, 90)
            self.assertEqual({f"{t:%H:%M:%S}" for t in sent}, {"08:35:00"}, start)
            self.assertGreaterEqual(len(sent), 89)
            self.assertEqual(len({t.date() for t in sent}), len(sent))     # 하루에 한 번

    def test_one_late_day_does_not_move_the_next(self):
        sent, _ = follow("2027-01-01T08:35:20", 20, extra=lambda n: 90 if n == 4 else 0)
        late = [t for t in sent if f"{t:%H:%M}" != "08:35"]
        self.assertEqual(len(late), 1)
        self.assertEqual({f"{t:%H:%M:%S}" for t in sent[-10:]}, {"08:35:00"})

    def test_missing_timer_stops_the_chain(self):
        for at in ("2027-01-01T08:36", "2027-01-01T12:00"):
            p = clock.plan(kst(at))
            with self.assertRaises(clock.Stop):
                clock.check_waited(p, kst(at) + timedelta(minutes=2))
        clock.check_waited(clock.plan(kst("2027-01-01T08:20")), kst("2027-01-01T08:21"))


class GitHub(unittest.TestCase):
    def test_other_clock(self):
        runs = [{"id": 9, "status": "in_progress"}, {"id": 8, "status": "pending"}, {"id": 7, "status": "in_progress"},
                {"id": 5, "status": "completed"}]
        self.assertIsNone(clock.other_clock(runs, 9, 7))        # 나를 이어 실행한 앞 실행이 끝나는 중
        self.assertEqual(clock.other_clock(runs, 9, 0), 7)      # 다른 고리가 돌고 있음
        self.assertEqual(clock.other_clock([{"id": 3, "status": "waiting"}], 9, 7), 3)

    def test_sends_only_to_the_one_workflow(self):
        seen = []

        def call(method, path, token, body=None):
            seen.append((method, path, body))
            return {"default_branch": "some/branch"}
        clock.start_target("key", call)
        self.assertEqual(seen, [("GET", "/repos/Ares-wjd/dataset", None),
                                ("POST", "/repos/Ares-wjd/dataset/actions/workflows/kis-token.yml/dispatches",
                                 {"ref": "some/branch"})])
        with self.assertRaises(clock.Stop):
            clock.start_target("", call)

    def test_retries_and_hides(self):
        def answers(*codes):
            left = list(codes)

            def opener(request, timeout):
                code = left.pop(0)
                if code >= 400:
                    raise urllib.error.HTTPError(request.full_url, code, "x", {}, io.BytesIO(b"secret-body"))
                return io.BytesIO(json.dumps({"ok": 1}).encode() if code == 200 else b"")
            return opener, left
        opener, left = answers(502, 429, 204)
        self.assertEqual(clock.github("POST", "/x", "key-value", {}, opener, lambda s: None), {})
        opener, left = answers(403, 200)
        with self.assertRaises(clock.Stop) as e:
            clock.github("POST", "/x", "key-value", {}, opener, lambda s: None)
        self.assertEqual(left, [200])                           # 권한 문제는 되풀이하지 않는다
        self.assertNotIn("key-value", str(e.exception))
        self.assertNotIn("secret-body", str(e.exception))

    def test_settings_match_the_workflow(self):
        with open(".github/workflows/clock.yml", encoding="utf-8") as f:
            text = f.read()
        for word in (f"wait timer {clock.DAY_WAIT}분", f"wait timer {clock.HOUR_WAIT}분", "vars.CLOCK == 'on'",
                     "cancel-in-progress: false"):
            self.assertIn(word, text)
        self.assertEqual(text.count("secrets."), 1)
        self.assertNotIn("pull_request", text)


if __name__ == "__main__":
    unittest.main()
