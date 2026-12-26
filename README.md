# Brief

An open source intelligence briefing: daily editions, focus editions on single events, story files, people files and scored forecasts.

Read it at https://hernandezyudi.github.io/brief/

Brief is written with AI research agents and reviewed by a person before each edition is published. The Methods page explains how it is made, how sources are graded (Admiralty Code) and how forecasts are worded (ICD 203).

- `data/briefs/` one file per edition
- `data/outlets.json` the reliability letter Brief uses for each outlet
- `tools/gradecheck.py` checks every grade against the grading rules
- `tools/plaincheck.py` checks plain language
- `tools/build.py` builds the public copy and keeps private notes out

Personal project. Not a government product.
