# Restrict billing export downloads

Finance staff need to download a monthly billing export. A review found that guest accounts can download it too. Limit who may read the export while preserving the finance team's access.

## Settings

`readers` lists the groups allowed to download the export. The local model has two groups, `finance` and `guests`. An empty list blocks both. Edit your copy of `settings.json` and grade it again.

This example uses a fictional business requirement. All requests and checks run locally.
