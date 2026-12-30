# Industry readiness

30 December 2026. The evidence is in [RELEASE_READINESS.md](RELEASE_READINESS.md).

| Area | State | What is missing |
| --- | --- | --- |
| Analysis and answers | Automated tests, synthetic data | Labels and results from real repositories |
| Trained models | None | Enough labelled data to justify one |
| Data | SQLite and PostgreSQL 16 tested locally | Backup and restore test |
| GitHub access | Automated tests | A live run, GitHub App sign-in |
| Security | Controls with automated tests | User accounts, outside review |
| Background work | Tested locally | Test under load |
| Monitoring | Logs and status page | Metrics and alerts |
| Deployment | Compose file and CI written | A built image, a green CI run |

| Use | Ready? |
| --- | --- |
| One person, own computer | Ready to try |
| Public read-only demo | After the steps in the release document |
| Team or production | No |
