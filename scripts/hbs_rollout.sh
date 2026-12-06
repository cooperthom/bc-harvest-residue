#!/usr/bin/env bash
# Paced HBS rollout: waste + normal billing by timber mark, 2022 and 2023, one district at a time.
# Stops at the first problem (rejected request, HTTP error, report not delivered) and writes analysis/out/hbs/rollout.STOP.
# Resumable: districts listed in analysis/out/hbs/rollout_done.txt are skipped.
# Usage: hbs_rollout.sh <email> "<code:Name> <code:Name> ..."
# Env ROLLOUT_KIND=hog switches to Hogged Tree Material (product HF, all billing types), with separate progress files.
# Env ROLLOUT_KIND=span: normal billing and Hogged Tree Material (HF) by mark for 2019-2021 and 2024, so grind and
#   logging can be compared over each mark's whole life, not just 2022-23 (grind timing check, hbs_hog_perm3.py).
# Env ROLLOUT_KIND=spanhog: Hogged Tree Material only, 2019-2021 and 2024 (districts without 2022-23 grind).
# Env ROLLOUT_KIND=flows: normal billing 2023, grouped by District Scaled and Scale Site, with grade detail (fibre flows).
set -uo pipefail
email=$1; list=$2
here=$(cd "$(dirname "$0")" && pwd); H=$(cd "$here/.." && pwd)/analysis/out/hbs; mkdir -p "$H"; P=$H/pdf
KIND=${ROLLOUT_KIND:-waste}; SUF=$([ "$KIND" = waste ] && echo "" || echo "_$KIND")
mkdir -p "$P"; DONE=$H/rollout${SUF}_done.txt; touch "$DONE"; LOG=$H/rollout${SUF}.log; REQS=$H/rollout${SUF}_requests.csv; STOPF=$H/rollout${SUF}.STOP
REQ_GAP=45; DIST_GAP=120; POLL_GAP=30; POLL_TRIES=30
stop() { echo "$(date +%F' '%T) STOP: $*" | tee -a "$LOG" > "$STOPF"; exit 1; }
rm -f "$STOPF"
for item in $list; do
  code=${item%%:*}; name=${item#*:}
  grep -qx "$name" "$DONE" && { echo "$(date +%T) skip $name (done)" >> "$LOG"; continue; }
  reqs=()
  YEARS="2022 2023"; GRP=districtMark; export HBS_SPGR=none
  if [ "$KIND" = hog ]; then KINDS=("0 1 2 3:hog"); PROD=HF
  elif [ "$KIND" = flows ]; then KINDS=("0:flows"); PROD=""; YEARS="2023"; GRP=districtScalesite; export HBS_SPGR=grades
  elif [ "$KIND" = spanhog ]; then KINDS=("0 1 2 3:hog"); PROD=HF; YEARS="2019 2020 2021 2024"
  elif [ "$KIND" = span ]; then KINDS=("0:normal" "0 1 2 3:hog"); PROD=""; YEARS="2019 2020 2021 2024"
  else KINDS=("2:waste" "0:normal"); PROD=""; fi
  for y in $YEARS; do for b in "${KINDS[@]}"; do
    bi=${b%%:*}; bt=${b#*:}
    [ "$KIND" = span ] && { [ "$bt" = hog ] && PROD=HF || PROD=""; }
    out=$("$here/hbs_request.sh" "$name $y $bt by mark" ${y}01 ${y}12 dist:$code "$PROD" "$bi" $GRP "$email" 2>&1 | head -2)
    echo "$(date +%T) $out" | head -1 >> "$LOG"
    r=$(echo "$out" | sed -n 's/.*-> request \([0-9]\+\).*/\1/p')
    [ -n "$r" ] || stop "$name $y $bt: request not accepted: $(echo "$out" | tr '\n' ' ' | cut -c1-300)"
    reqs+=("$r:$name:$y:$bt"); echo "$r,$name,$code,$y,$bt" >> "$REQS"
    sleep $REQ_GAP
  done; done
  for rq in "${reqs[@]}"; do
    r=${rq%%:*}; ok=0
    for i in $(seq 1 $POLL_TRIES); do
      code_ct=$(curl -sL -m 120 -o "$P/$r.pdf" -w "%{http_code} %{content_type}" "https://a100.gov.bc.ca/pub/hbs/ReportDelivery/$r.pdf" || echo "curl-fail")
      case "$code_ct" in "200 application/pdf"*) ok=1; break;; esac
      rm -f "$P/$r.pdf"; sleep $POLL_GAP
    done
    [ $ok = 1 ] || stop "$rq not delivered after $((POLL_TRIES*POLL_GAP))s (last: $code_ct)"
    echo "$(date +%T) downloaded $rq ($(stat -c %s "$P/$r.pdf") bytes)" >> "$LOG"
    sleep 5
  done
  echo "$name" >> "$DONE"
  echo "$(date +%T) DONE $name" >> "$LOG"
  sleep $DIST_GAP
done
echo "$(date +%F' '%T) ROLLOUT COMPLETE" >> "$LOG"
