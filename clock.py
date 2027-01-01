"""매일 08:35(한국 시각)에 다른 저장소의 작업 하나를 실행하는 시계. 표준 라이브러리만 쓴다.

    python clock.py plan    이번 실행이 얼마나 기다릴지 정한다
    python clock.py wake    실제로 기다렸는지 확인하고, 시각을 맞춘 뒤 작업을 실행한다
    python clock.py next    자기 자신을 다시 실행해 다음 기다림을 건다
    python clock.py collect 그날의 수집 시계(collect.yml)를 실행한다
    python clock.py alive   한 달 가까이 커밋이 없으면 날짜만 적은 커밋을 남긴다

날마다 08:35에 맞춘 뒤 다시 거므로 늦어진 만큼이 다음 날로 넘어가지 않는다.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HOUR, MINUTE = 8, 35              # 실행할 시각
DAY_WAIT, HOUR_WAIT = 1425, 60    # 환경 clock-day와 clock-hour의 wait timer(분). 환경 설정과 같아야 한다
SOON = 75                         # 남은 시간이 이 안이면 깨어 있는 채로 기다린다(분)
SLACK = 3                         # 하루를 기다린 뒤 이만큼은 남아야 한다(분)
TOO_LATE = 6 * 60                 # 이보다 늦게 깨면 그날은 넘긴다. 그날 것은 예비 예약이 맡는다(분)
TARGET_REPO, TARGET_WORKFLOW = "Ares-wjd/dataset", "kis-token.yml"
ALIVE_DAYS = 25                   # 공개 저장소는 60일 동안 활동이 없으면 예약이 든 워크플로가 꺼진다


class Stop(Exception):
    """이유를 적고 실패로 끝낸다."""


def next_target(now: datetime) -> datetime:
    local = now.astimezone(KST)
    today = local.replace(hour=HOUR, minute=MINUTE, second=0, microsecond=0)
    return today if local < today else today + timedelta(days=1)


def plan(now: datetime) -> dict:
    target = next_target(now)
    left = (target - now).total_seconds() / 60
    kind, minutes = ("soon", 0) if left <= SOON else \
        ("day", DAY_WAIT) if left >= DAY_WAIT + SLACK else ("hour", HOUR_WAIT)
    return {"kind": kind, "minutes": minutes, "started": int(now.timestamp()), "target": int(target.timestamp())}


def check_waited(p: dict, now: datetime) -> None:
    waited = (now.timestamp() - int(p["started"])) / 60
    if waited < int(p["minutes"]) - 2:
        raise Stop(f"{p['minutes']}분을 기다려야 하는데 {waited:.0f}분 만에 깼습니다. "
                   f"환경 clock-{p['kind']}의 wait timer가 {p['minutes']}분인지 확인해 주세요. 되풀이하지 않으려고 여기서 멈춥니다.")


# GitHub -------------------------------------------------------------------
def github(method: str, path: str, token: str, body: dict | None = None, opener=urllib.request.urlopen,
           sleep=time.sleep) -> dict:
    """잠깐의 실패만 다시 시도한다. 오류의 본문은 적지 않는다."""
    for n in range(5):
        request = urllib.request.Request(
            f"https://api.github.com{path}", method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "clock"})
        try:
            with opener(request, timeout=30) as r:
                text = r.read()
                return json.loads(text) if text else {}
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise Stop(f"GitHub가 거절했습니다({method}, HTTP {e.code}).") from None
            why = f"HTTP {e.code}"
        except OSError as e:
            why = type(e).__name__
        if n < 4:
            sleep(5 * 2 ** n)
    raise Stop(f"GitHub에 연결하지 못했습니다({method}, {why}).")


def start_target(token: str, call=github, workflow: str = TARGET_WORKFLOW, inputs: dict | None = None) -> None:
    if not token:
        raise Stop("비밀 DATASET_ACTIONS_KEY가 없습니다.")
    branch = call("GET", f"/repos/{TARGET_REPO}", token)["default_branch"]
    call("POST", f"/repos/{TARGET_REPO}/actions/workflows/{workflow}/dispatches", token,
         {"ref": branch} | ({"inputs": inputs} if inputs else {}))


def other_clock(runs: list[dict], me: int, before: int | None) -> int | None:
    """이미 돌고 있는 다른 고리. 자기를 이어 실행한 앞 실행은 뺀다."""
    return next((r["id"] for r in runs if r["status"] in ("waiting", "in_progress") and r["id"] < me
                 and r["id"] != before), None)


# 명령 ---------------------------------------------------------------------
def output(**values) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.writelines(f"{k}={v}\n" for k, v in values.items())


def show(epoch: float) -> str:
    return f"{datetime.fromtimestamp(epoch, KST):%m-%d %H:%M:%S}"


def main(job: str) -> None:
    env, here = os.environ, os.environ.get("GITHUB_REPOSITORY", "")
    if job == "plan":
        runs = github("GET", f"/repos/{here}/actions/workflows/clock.yml/runs?per_page=30", env["GH_TOKEN"])
        if other := other_clock(runs["workflow_runs"], int(env["GITHUB_RUN_ID"]), int(env.get("BEFORE") or 0)):
            print(f"이미 도는 시계가 있어({other}) 그만둡니다.")
            return output(kind="none")
        p = plan(datetime.now(timezone.utc))
        print(f"다음 실행: {show(p['target'])}, 이번에 기다릴 시간: {p['minutes']}분({p['kind']})")
        output(**p)
    elif job == "wake":
        p = json.loads(env["PLAN"])
        check_waited(p, datetime.now(timezone.utc))
        output(waited="yes")
        if p["kind"] == "hour":
            return print("08:35에 맞추는 중입니다. 다음 기다림을 겁니다.")
        target = int(p["target"])
        late = (time.time() - target) / 60
        if late > TOO_LATE:
            return print(f"{late:.0f}분 늦게 깨서 이번은 넘깁니다.")
        output(day="yes")       # 아래의 실행이 실패해도 그날의 수집 시계는 건다
        print(f"깬 때: {show(time.time())}")
        while (left := target - time.time()) > 0:
            time.sleep(min(left, 60))
        start_target(env.get("DATASET_ACTIONS_KEY", ""))
        print(f"실행을 보낸 때: {show(time.time())}")
    elif job == "next":
        github("POST", f"/repos/{here}/actions/workflows/clock.yml/dispatches", env["GH_TOKEN"],
               {"ref": env["GITHUB_REF_NAME"], "inputs": {"before": env["GITHUB_RUN_ID"]}})
        print("다음 기다림을 걸었습니다.")
    elif job == "collect":
        github("POST", f"/repos/{here}/actions/workflows/collect.yml/dispatches", env["GH_TOKEN"], {"ref": env["GITHUB_REF_NAME"]})
        print("그날의 수집 시계를 걸었습니다.")
    elif job == "alive":
        last = github("GET", f"/repos/{here}/commits?per_page=1", env["GH_TOKEN"])[0]["commit"]["committer"]["date"]
        age = datetime.now(timezone.utc) - datetime.fromisoformat(last.replace("Z", "+00:00"))
        if age < timedelta(days=ALIVE_DAYS):
            return print(f"마지막 커밋이 {age.days}일 전이라 그대로 둡니다.")
        path, body = f"/repos/{here}/contents/alive.txt", {"message": "시계가 살아 있음"}
        body["sha"] = github("GET", path, env["GH_TOKEN"])["sha"]
        body["content"] = base64.b64encode(f"{datetime.now(KST):%Y-%m-%d}\n".encode()).decode()
        github("PUT", path, env["GH_TOKEN"], body)
        print("날짜를 적은 커밋을 남겼습니다.")
    else:
        raise Stop(f"모르는 명령: {job}")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Stop as e:
        print(f"::error::{e}")
        sys.exit(1)
