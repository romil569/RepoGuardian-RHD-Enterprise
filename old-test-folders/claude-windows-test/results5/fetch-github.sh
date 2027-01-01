cd "$(dirname "$0")/github"; date -u +%FT%TZ > fetched-at.txt
f(){ n=$1 r=$2
 gh api "repos/$r" > $n-repo.json & gh api "repos/$r/languages" > $n-languages.json &
 gh api --paginate --slurp "repos/$r/issues?state=open&per_page=100" > $n-open.json &
 gh api --paginate --slurp "repos/$r/pulls?state=open&per_page=100" > $n-pulls.json &
 gh api --paginate --slurp "repos/$r/releases?per_page=100" > $n-releases.json &
 gh api "repos/$r/commits?per_page=100" > $n-commits.json &
 gh api "repos/$r/issues?state=all&sort=updated&per_page=100" > $n-recent.json &
 git -C clone-$n pull -q & wait; }
f demo romil569/RepoGuardian-Demo & f express expressjs/express & f httpie httpie/cli & wait; ls -la *.json
