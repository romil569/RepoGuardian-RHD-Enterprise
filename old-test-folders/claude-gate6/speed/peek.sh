# peek.sh <run folder> <max seconds>: waits until that run ends (or the time is up), then shows progress
cd /c/Users/YOU/Desktop/RepoGuardian-RHD-Enterprise-main/claude-gate6/speed
for i in $(seq 1 $(( $2 / 5 ))); do [ -f "ten4/$1/results.json" ] && break; sleep 5; done
date +%T; tail -1 ten4-gpu.log | cut -c1-140; ls ten4 | tr '\n' ' '; echo
grep -hE "^\[.*(plan took|=== .*hidden)|^!!!" "ten4/$1/log.txt" 2>/dev/null | cut -c1-160; [ -f "ten4/$1/results.json" ] && echo RUN-ENDED; true
