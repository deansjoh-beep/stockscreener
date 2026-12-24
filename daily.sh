#!/usr/bin/env bash
# 평일 하루치 실행: 14:50 잠정, 16:00 확정 (한국 시각).
# GitHub 예약 시작이 몇 시간씩 늦어서, 예약은 2시간마다 걸어 두고
# 너무 일찍 시작한 실행은 10:20까지 기다렸다가 새 실행(workflow_dispatch)을 띄운다.
# (GitHub 실행 한 번은 최대 6시간이라 16:00 확정까지 한 번에 기다릴 수 있는 시작 시각은 10시 15분쯤 이후)
export TZ=Asia/Seoul
D=$(date +%Y%m%d)
DOW=$(date +%u)
NOW=$(date +%H%M)
PRIVATE="${REPO_PRIVATE:-false}"

if [ "$DOW" -ge 6 ]; then echo "주말이라 쉼"; exit 0; fi
if [ -f "output/signals_${D}.md" ]; then echo "오늘 확정 결과가 이미 있음"; exit 0; fi
if [ "$NOW" -ge 1700 ]; then echo "17시 이후 시작이라 쉼 (수동 실행으로 돌리기)"; exit 0; fi

if [ "$NOW" -lt 1015 ]; then
  if [ "$PRIVATE" = "true" ]; then echo "비공개 저장소라 긴 대기를 하지 않음"; exit 0; fi
  t=$(date -d "today 10:20" +%s); n=$(date +%s); w=$((t-n)); max=$((340*60))
  [ "$w" -gt "$max" ] && w=$max
  echo "$((w/60))분 대기 후 새 실행 요청"; sleep "$w"
  gh workflow run screener.yml -f mode=daily && echo "새 실행 요청함"
  exit 0
fi
if [ "$PRIVATE" = "true" ] && [ "$NOW" -lt 1430 ]; then echo "비공개 저장소라 긴 대기를 하지 않음"; exit 0; fi

wait_until() {
  local t n; t=$(date -d "today $1" +%s); n=$(date +%s)
  if [ "$t" -gt "$n" ]; then echo "$1 까지 대기 ($(( (t-n)/60 ))분)"; sleep $((t-n)); fi
}
save() {
  git add output
  git diff --cached --quiet || git commit -q -m "결과 $(date +%F_%H%M)"
  for i in 1 2 3; do git pull -q --rebase && git push -q && return 0; sleep 5; done
  return 1
}

if [ "$NOW" -lt 1530 ] && [ ! -f "output/signals_${D}_intraday.md" ]; then
  wait_until 14:50
  python screener.py --intraday --require-today && save
fi
wait_until 16:00
git pull -q --rebase
if [ ! -f "output/signals_${D}.md" ]; then
  python screener.py --require-today && save
fi
exit 0
