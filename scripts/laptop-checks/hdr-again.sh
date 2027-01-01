cd "$(dirname "$0")/.."; L="$(pwd)/claude-final/logs"; W="$(pwd -W)/claude-final/proof-work"; S=$(date +%s); rm -f $L/hdr.stop; mv claude-final/final-hdr claude-final/final-hdr-08d82fe; cp $L/final-hdr.log $L/final-hdr-08d82fe.log
( timeout 600 node claude-final/health.mjs claude-final/logs/hdr.stop > $L/final-health.log 2>&1 ) &
( timeout 480 node claude-final/hdrwalk.mjs frontend claude-final/final-hdr --finding=HDR-1 > $L/final-hdr.log 2>&1; echo "[exit $? $(( $(date +%s)-S )) s]" >> $L/final-hdr.log; touch $L/hdr.stop ) &
cd backend; for t in handoff fast; do ( HDR_WORK_DIR="$W/$t" timeout 400 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_hdr_$t.py > $L/v3-$t.log 2>&1; echo "[exit $?]" >> $L/v3-$t.log ) & done; wait
for t in handoff fast; do echo "## $t"; grep -E '^FAILED|^ERROR|passed|failed|exit' $L/v3-$t.log; done; cut -c1-300 $L/final-hdr.log; cat $L/final-health.log
