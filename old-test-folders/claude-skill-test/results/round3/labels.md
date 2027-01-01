# Round 3 labels (right / debatable / wrong), scripts frozen first
| Rule | psf/black | scrapy/scrapy |
|---|---|---|
| Release, names a published release | 1/0/0 (3880) | none |
| Release, labelled regression | none | none |
| Release, opened shortly after | none | 0/0/1 (7568) |
| Security | none listed | none listed |
| Missing details | 0/1/3 | 1/2/0 |
| PR reasons, 20 PRs each | 25/0/0 | 23/0/0 |
Missing details: black wrong 2843, 4208, 2407; debatable 1035. scrapy right 3745; debatable 1225, 2141.
Misses: security black 5546, scrapy 7500. Release black 1581 (only in the unmatched-versions line).
Duplicates read in black (interpretation): 348/1483, 1254/4075, 3449/4244, 3399/3946 (also in similar_wording), 1001/1035 (least certain).
