# The pages of a disk: decisions that the code alone does not explain

Where things are: `Steps.swift` works out where the four steps stand (no state of its own), `Model.swift` holds what is known of a disk
(`VolumeState`), `Kept.swift` what is stored of it, `JobFiles.swift` (ExFATCore) finds the place of a copy in a chosen folder.

**The last look**
* It counts only as long as the disk stays plugged in and the app stays open (`lookedAt` is not stored, and goes when the disk goes): what was done with
  the disk elsewhere nobody knows. Any check that began after all the work had ended counts, also one made in step 1.
* While step 4 is green, the free space is measured every 5 seconds. The same space does not prove anything - that is what the check is for -, but
  another one is reason enough to look again.
* A disk that has not answered for 20 seconds (the source, or the one with the copy) is not safe to format; the page names it.
* macOS itself writes to a disk (search index). Then the look is "disturbed", and is simply made again; the copy is not called out of date for that.

**Of which state of the disk is a copy?** (`CheckReport.key`, `copyFits`)
* A copy remembers the key of the report that it was given. Another key now: copy again (what is there is skipped).
* A copy made before any check has no key. Then a read-out made after it, for the key of now, says the same: it has compared the copy's list with the disk.
* A report that did not see everything, or that was made while somebody wrote, has no key.

**What a read-out can make good**
* What the copy lacks, and files that it has only in part. Not a copy that was found wrong: it looks fine from outside, so it is made again in its place.

**What was lost on the disk before anything was copied** (a folder written into a film, two files on the same space)
* No open point: there is nothing to wait for, and no copy makes it good. But the copy looks complete, so step 2 and the green step 4 say it.

**Saved reports**
* Before any copy, a saved report is thrown out when the free space is another one. Once a copy has begun it stays: macOS writes a little at every mount,
  and the last look comes anyway.
* A report without a key (older version) is always out of date.

**Stored results** (`硬盘记录/<UUID>.json` in the app's folder)
* "running" in such a file means: the app was gone in the middle of it. It is written down at the start, once a minute, and when the app is quit (as
  "stopped" then).
* Programs that run as the user notice by themselves that the app is gone. The check and the read-out, running as administrator, are started with
  `--while` and the number of the app's process, and end when it is gone. One of an older version does not: the next start of the app tells it to stop
  (its stop file is in the record), or else nothing could go on there - unless a second copy of the app is open, which may own it.
* Two disks with one number (one cloned from the other) are kept apart while the app is open; for the second one nothing is stored or loaded.
* What was settled with “看过了” belongs to the key of the disk and to the number in the point: 6.3 MB settled does not settle 7 MB.

**What only the person can judge**
* Something that was copied, and neither the disk nor the copy has any more (GONE_BOTH, said by the copier once): an open point with “看过了”. Something
  that was not copied and is not on the disk any more (GONE_UNCOPIED): “是我删掉的” in the list, the copy is brought up to date without it.
* Files in the copy with the content of other files (OVERWRITTEN_IN_COPY, copied before the check): named over the result and in the list. No open point:
  the content is lost, and nothing can be read out for them.

**The copy is not in its place**
* If the disk with the copy is not plugged in, nothing is said about the copy ("away", never "gone").
* If it is plugged in and the folder is not there, “全部重拷” is offered but not put forward: putting the folder back is quicker, and the page notices it.

**Where a copy goes** (`JobPlace`)
* The lists say which disk they are about; the name of the folder is only a name. If a folder inside a copy was chosen, the one above the copy is taken:
  a copy in a copy would be taken for a part of it.
* Lists of version 1.2.1 do not name the disk: some of their files are looked for on this one (`ListSample`).

**No permission** (EPERM on the disk itself): the way to the system settings is the main button only as long as macOS really refuses.
