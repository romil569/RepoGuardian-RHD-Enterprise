cd github; mkdir -p det
i(){ gh api "repos/$2/issues/$3" > det/$1-$3.json && gh api --paginate --slurp "repos/$2/issues/$3/comments?per_page=100" > det/$1-$3-c.json; }
p(){ gh api "repos/$2/pulls/$3" > det/$1-pr-$3.json; gh api --paginate --slurp "repos/$2/pulls/$3/files?per_page=100" > det/$1-pr-$3-files.json; }
export -f i p
{ for n in 6735 7443 5021 7651 6167 3186 5103 5540 6102 7188 7630 7638 7676 4486 7140 7141 7442 6238 7593 6860 5258 6453 7643 7655 7648 4601 4934 7652 7653 7658 6245; do echo i requests psf/requests $n; done
for n in 7413 7184 7065 7213 7415 7051; do echo p requests psf/requests $n; done
for n in 1812 1710 1202 1622 1640 1413 1834 1616 1617 480 576 1270 1632 452 685 1589 1629 1504 1511 239 1338 1417 1587 1701 2039; do echo i httpie httpie/cli $n; done
for n in 1494 1971 2022 1968 1959 1908; do echo p httpie httpie/cli $n; done
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do echo i demo romil569/RepoGuardian-Demo $n; done
for n in 15 16 17 18; do echo p demo romil569/RepoGuardian-Demo $n; done; } | xargs -P 8 -L1 bash -c '"$0" "$@"'
for r in requests:psf/requests httpie:httpie/cli; do gh api -X GET search/issues -f q="repo:${r#*:} is:pr is:merged merged:>=$( [ ${r%%:*} = httpie ] && echo 2024-11-01T17:33:07Z || echo 2026-05-14T19:27:15Z)" -f per_page=100 > ${r%%:*}-merged.json; done
ls det | wc -l; find det -size 0
