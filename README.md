# dataset-index

매일 08:35(한국 시각)에 비공개 저장소의 작업 하나를 실행하는 시계. 데이터와 다른 서비스의 키는 두지 않는다.
여기 있는 비밀은 그 저장소 하나의 Actions만 실행할 수 있는 GitHub 키(`DATASET_ACTIONS_KEY`)뿐이다.

GitHub의 예약(cron)은 몇 시간씩 늦을 때가 있어, 환경의 wait timer로 기다렸다가 08:35에 맞춰 보낸다.

## 도는 방법

1. 08:35에 작업을 보내고 자기 자신을 다시 실행한다.
2. 새 실행이 환경 `clock-day`에서 1,425분을 기다린다. 기다리는 동안 서버를 쓰지 않는다.
3. 다음 날 08:21쯤 깨어 08:35까지 맞춘 뒤 1번으로 간다. 날마다 08:35에 다시 맞추므로 시각이 밀리지 않는다.

- 다른 시각에 시작하면 `clock-hour`(60분)를 되풀이해 08:35에 맞춘다. 하루까지 걸릴 수 있다.
- 고리가 끊기면 하루 두 번의 예약이 다시 잇는다. 고리가 살아 있으면 예약은 차례를 기다리다 취소된다(목록에 취소로 남는다).
- 타이머가 없는데도 바로 깨면 되풀이하지 않고 실패로 끝난다.
- 공개 저장소는 60일 동안 활동이 없으면 예약이 든 워크플로가 꺼진다. 25일 넘게 커밋이 없으면 `alive.txt`에 날짜를 적는 커밋을 남긴다.

## 켜기

1. Settings > Environments에서 환경 두 개를 만들고 Wait timer를 켠다: `clock-day`는 1425분, `clock-hour`는 60분.
2. Settings > Secrets and variables > Actions의 Secrets에 `DATASET_ACTIONS_KEY`를 넣는다.
   fine-grained 토큰이고, 저장소는 실행할 저장소 하나만, 권한은 Actions의 Read and write 하나만 준다.
3. 같은 화면의 Variables에 `CLOCK`을 `on`으로 넣는다.
4. Actions > "시계(매일 08:35)" > Run workflow를 한 번 누른다.

끄려면 `CLOCK`을 `off`로 바꾸고, 기다리고 있는 실행을 취소한다.
시험: `python3 -m unittest`
