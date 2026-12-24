#!/usr/bin/env bash
# 평일 하루 한 번 시작해서 14:50 잠정, 16:00 확정을 돌린다 (한국 시각).
export TZ=Asia/Seoul
D=$(date +%Y%m%d)
if [ -f "output/signals_${D}.md" ]; then echo "오늘 확정 결과가 이미 있음"; exit 0; fi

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

NOW=$(date +%H%M)
if [ "$NOW" -lt 1530 ]; then
  wait_until 14:50
  python screener.py --intraday --require-today && save
fi
wait_until 16:00
git pull -q --rebase
if [ ! -f "output/signals_${D}.md" ]; then
  python screener.py --require-today && save
fi
exit 0
