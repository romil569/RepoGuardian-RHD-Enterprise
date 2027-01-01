cd "$(dirname "$0")/.."; L="$(pwd)/claude-final/logs"; S=$(date +%s); rm -f $L/hdr.stop
( timeout 600 node claude-final/health.mjs claude-final/logs/hdr.stop > $L/final-health.log 2>&1 ) &
( timeout 560 node claude-final/hdrwalk.mjs frontend claude-final/final-hdr --finding=HDR-1 > $L/final-hdr.log 2>&1; echo "[exit $? $(( $(date +%s)-S )) s]" >> $L/final-hdr.log; touch $L/hdr.stop ) &
cd backend; PY=.venv/Scripts/python.exe; P="$PY -m pytest -q -p no:cacheprovider"
H="tests/test_hdr_session.py tests/test_hdr_engine.py tests/test_hdr_fast.py"
$P --collect-only $H 2>/dev/null | tr -d '\r' | grep '::' | sed 's/\[.*//; s#^backend/##' | awk '!s[$0]++' > $L/ids.txt
for i in 0 1 2; do ( timeout 560 $P $(awk -v i=$i 'NR%3==i' $L/ids.txt) > $L/new-$i.log 2>&1; echo "[exit $? $(( $(date +%s)-S )) s]" >> $L/new-$i.log ) & done
( timeout 560 $P --ignore=tests/test_hdr_session.py --ignore=tests/test_hdr_engine.py --ignore=tests/test_hdr_fast.py tests > $L/new-3.log 2>&1; echo "[exit $? $(( $(date +%s)-S )) s]" >> $L/new-3.log ) &
$P --collect-only tests 2>&1 | tail -1 > $L/new-total.log
wait; for i in 0 1 2 3; do echo "## tests $i"; grep -E '^FAILED|^ERROR|passed|failed|exit' $L/new-$i.log; done; cat $L/new-total.log; cut -c1-420 $L/final-hdr.log; cat $L/final-health.log
