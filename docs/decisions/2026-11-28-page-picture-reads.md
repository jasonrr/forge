# Page picture reads and failed output writes

## Deviations

- review commit 947d96b — deviation: expanded the denied-picture-read fix at the user's request to resolve all review p2s before approval. Render before writes, reject special picture files, validate sequence optional fields, and stage changed page files with hard-linked originals so failed publication can restore them without allocating another copy of the old page on filesystems supporting hard links. Backups stay available if the filesystem refuses rollback. — parked: none; #64, #65 and #66 are included in this PR.
- review commit ece8fff — deviation: support filesystems without hard links by copying backups with preserved timestamps, and reject a special-file version stamp before reading it. — parked: https://github.com/jasonrr/forge/issues/71 (p3 staging cleanup after process interruption or cleanup failure).
