cd "$(dirname "$0")/github"
i(){ gh api "repos/$2/issues/$3" > det/$1-$3.json && gh api --paginate --slurp "repos/$2/issues/$3/comments?per_page=100" > det/$1-$3-c.json; }
p(){ gh api "repos/$2/pulls/$3" > det/$1-pr-$3.json; gh api --paginate --slurp "repos/$2/pulls/$3/files?per_page=100" > det/$1-pr-$3-files.json; }
export -f i p
{ for n in 2246 2247 6428 6724 7350 7560 2432 4944 5249 7564 7140 6669 3346 2526 6370 6579 7538 7658 7672 7673 7664 7547 7231 4059 7592 6689 7573 6136 4680; do echo i express expressjs/express $n; done
for n in 5492 7550 5311 3730 7551 6382; do echo p express expressjs/express $n; done
for n in 1202 1622 1640 1834 1812 1588 1710 1597 2039 797 800 1338 1539 480 576 1270 1632 452 685 1589 1629 1504 1511 1616 1617 1413; do echo i httpie httpie/cli $n; done
for n in 2022 2029 1992 1934 1932 1993; do echo p httpie httpie/cli $n; done
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do echo i demo romil569/RepoGuardian-Demo $n; done
for n in 15 16 17 18; do echo p demo romil569/RepoGuardian-Demo $n; done; } | xargs -P 8 -L1 bash -c '"$0" "$@"'
gh api -X GET search/issues -f q="repo:expressjs/express is:pr is:merged merged:>=2026-10-09T12:50:31Z" -f per_page=100 > express-merged.json
gh api -X GET search/issues -f q="repo:httpie/cli is:pr is:merged merged:>=2024-11-01T17:33:07Z" -f per_page=100 > httpie-merged.json
find det -size 0
