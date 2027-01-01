"""평일에 정해진 시각마다 다른 저장소의 수집 작업을 실행한다. 08:35의 시계(clock.py)가 건다. 표준 라이브러리만 쓴다.

    python day.py plan            오늘 걸지 정한다
    python day.py send 10:15      기다린 뒤 제때면 실행한다
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone

import clock

WORKFLOW = "collect.yml"
# 환경의 wait timer(분). 08:36쯤 시작하므로 정해진 시각 바로 뒤에 깬다. 환경 이름은 collect-1015처럼 짓는다
WAITS = {"10:15": 100, "11:35": 180, "13:35": 300, "14:45": 370, "20:20": 705}
EVENING = "20:20"
LATE_MIN = 30                     # 장중 것은 40분이 지나면 받을 수 없다. 준비하는 시간을 뺐다
FROM, UNTIL = "08:30", "12:00"    # 이 사이에 시작했을 때만 건다


def at(now: datetime, hhmm: str) -> datetime:
    return datetime.combine(now.astimezone(clock.KST).date(), datetime.strptime(hhmm, "%H:%M").time(), clock.KST)


def goes(now: datetime) -> bool:
    return now.astimezone(clock.KST).weekday() < 5 and at(now, FROM) <= now < at(now, UNTIL)


def check(slot: str, started: int, now: datetime) -> float | None:
    """정해진 시각 1분 뒤까지 더 기다릴 초. 너무 늦었으면 None."""
    waited = (now.timestamp() - started) / 60
    if waited < WAITS[slot] - 2:
        raise clock.Stop(f"{WAITS[slot]}분을 기다려야 하는데 {waited:.0f}분 만에 깼습니다. "
                         f"환경 collect-{slot.replace(':', '')}의 wait timer가 {WAITS[slot]}분인지 확인해 주세요.")
    target = at(datetime.fromtimestamp(started, timezone.utc), slot) + timedelta(minutes=1)
    if slot != EVENING and now > target + timedelta(minutes=LATE_MIN):
        return None
    return max(0.0, (target - now).total_seconds())


def main(args: list[str]) -> None:
    now = datetime.now(timezone.utc)
    if args == ["plan"]:
        go = goes(now)
        print("오늘의 수집을 겁니다." if go else f"평일 {FROM}~{UNTIL}에 시작한 것이 아니라 걸지 않습니다.")
        return clock.output(go="yes" if go else "no", started=int(now.timestamp()))
    if len(args) == 2 and args[0] == "send" and args[1] in WAITS:
        left = check(args[1], int(os.environ["STARTED"]), now)
        if left is None:
            return print("너무 늦어 이번 회차는 넘깁니다.")
        time.sleep(left)
        clock.start_target(os.environ.get("DATASET_ACTIONS_KEY", ""), workflow=WORKFLOW,
                           inputs={"part": "evening" if args[1] == EVENING else "estimate"})
        return print(f"실행을 보낸 때: {clock.show(time.time())}")
    raise clock.Stop("모르는 명령")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except clock.Stop as e:
        print(f"::error::{e}")
        sys.exit(1)
