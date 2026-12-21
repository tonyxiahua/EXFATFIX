# The pages of a disk: decisions that the code alone does not explain

Where things are: `Steps.swift` works out where the four steps stand (no state of its own), `Model.swift` holds what is known of a disk
(`VolumeState`), `Kept.swift` what is stored of it, `JobFiles.swift` (ExFATCore) finds the place of a copy in a chosen folder and reads its lists.

**Three steps on the screen, four in the rules** (since 1.4; `Stage` in `DiskWords.swift`): 体检 is 1, 拷出来 is 2 and 3, 换格式 is 4. Whatever is said
below of step 3 happens on the page 拷出来.
* Copying and reading out cannot be one run. What the Mac cannot see has to come from the raw device, as administrator, at the true places; everything else
  has to be copied through macOS, as the person, with what only macOS knows of a file (its marks, its attributes, files that only the Mac sees). Two programs,
  two lists, two folders. So the page says openly that there are two parts, shows which one is going on, and starts the second by itself.
* The read-out goes first when a check has found files that the Mac cannot see (`extract --hidden-only`): the password is asked for while the person is still
  there, it is short, and the long part then runs alone. It writes down which folders it has read as a whole (`extract.folders.tsv`): so it counts for what the
  copy then finds missing, though the copy's list did not exist yet. If the copy lacks more than that, the page asks for one more read-out, with the list.
* Who does not want to give the password now can copy first (“先拷其余的”); then it is the other way round, as it was up to 1.3.
* The disk is the progress bar: the cells that are lit are those that have been read (`DiskMap.swift`, `BigDisk.swift`). The check, the copy and the pass that
  compares go through it from left to right; where a file really lies is not shown, only how much is done and where the 16 TiB line is.
* A page has one blue button. `DiskPage.swift` picks the page from the state, top down; what is running comes first, then what went wrong, then what is next.
* The headline of a copy says when all of it will be over (both the copying and the comparing), from the speed of the last minutes. Without a speed there is
  no time, and nothing is made up.

**The last look** has two halves: a check of the disk, and one pass over the whole lists of the copy and of the read-out (`CountJob`, `ListCheck`): every
file there, as large and as old as it was written down. They read different disks, so both at once take no longer.
* Contents are not read again: a file in the copy that was replaced by another one of the same size and date is not noticed. Only checking the whole copy
  once more could tell, and that takes a day. The quick looks in between (`JobSample`) only notice that something big is gone.
* It counts as long as the disk stays plugged in, the app stays open, and nothing is written to the disk: macOS tells of that (`DiskWatch`, FSEvents), and
  the free space is measured every 5 seconds. What macOS writes there for itself does not count. It also lapses after an hour; after 10 minutes if macOS
  says nothing about this disk. That time begins when all of the look is done (on a slow disk it can take longer than that), and goes on while the Mac
  sleeps (`uptime`; only how long a disk has not answered is measured without the sleep: `awake`).
* While step 4 is green the copies are gone through again once a minute (or as often as costs 5 % of the time): nobody tells when something is taken out of them.
* The check reads the disk itself. What was written in the minute before can still be in the Mac's memory only, and the check would not see it: then the look
  does not count (`Touch.justBefore`). The check of the last look is started with `--flush` as well: macOS first writes what it still holds for this disk.
* Any check that began after all the work had ended counts, also one made in step 1. `lookedAt` is not stored: what was done with the disk while the app
  was closed nobody knows.
* A disk that has not answered for 20 seconds (the source, or the one with the copy) is not safe to format; the page names it.
* macOS itself writes to a disk (search index). Then the look is "disturbed", and is simply made again; the copy is not called out of date for that.
* The warning not to write to the disk stays on the green page: it is true until the disk is formatted.

**Of which state of the disk is a copy?** (`CheckReport.key`, `fits`)
* A copy remembers the key of the report that it was given. Another key now: copy again (what is there is skipped). So if something is deleted or renamed
  on the disk between check and copy, the last look asks for one more copy, which copies nothing: the copier cannot say what the check would have seen.
* A copy made before any check has no key. Then a read-out made after it, for the key of now, says the same: it has compared the copy's list with the disk.
* A report that did not see everything, or that was made while somebody wrote, has no key.

**What the copy lacks** (`CopyGaps`, from the copier's list of problems; `stillLacks`: less what the read-out has)
* A read-out makes good only what its own list names: a file by its path; a folder that the Mac could not open if anything at all in it was found - and
  only by a read-out that has looked for it (`isFollowed`): one made with this copy's list at hand, or with the list of another copy of the same disk that
  lacked all of it too (a second copy, or the same one tried again). What it has not found stays open by name, with “看过了”.
* While a copy runs only numbers are known, not names. Folders that the Mac does not open are told of apart from files that cannot be read, and calmly as long
  as there are no more of them than the check has found closed, with all that is hidden in them read out before (`closedAndRead`); else they are still to be read.
* A folder beyond the line that does not open on the Mac and is empty on the disk (a real disk had eleven) is not taken for empty: what the Mac once wrote into it
  may have been written over elsewhere. It is looked at once more on the disk itself, and then the person is asked (“看过了”).
* That needs both lists. If one of the disks is away when a job ends, they are compared as soon as both are there (`weighIfNeeded`); until then the page
  names the disk that is missing, and says nothing about what was not found.
* Not on the disk any more, and not or only half in the copy (GONE_UNCOPIED, HALF_COPIED, files with a hole from an earlier run): only the person knows
  what became of it. “是我删掉的” in the list settles that, for these very names, whatever the disk is like later and whatever the copier calls it the next
  time; so all of it is one group there (`joinGone`) with one button. If the copy has a file of the same size, date and number on the disk under another
  name, it was only renamed: no problem. Of a film that it had only just begun the copier writes no more than a note (`half_left`): its words tell.
* Copied before, and now gone from the copy or spoiled there, while the Mac does not open its folder on the disk any more (LOST_SINCE, SPOILED): to copy once
  more is no use. It counts as lacking, and the read-out gets it.
* A copy that was found wrong looks fine from outside: it is made again in its place, though the read-out may have that file too.
* Files whose place on the disk was given to others, copied before a check had found that: the copy has something of that name. The page asks the person
  to look at them; nothing can do better.

**What was lost on the disk before anything was copied**, or is in the copy not as it was on the disk with the person's knowledge (`lost`)
* No open point: there is nothing to wait for. But the copy looks complete, so the green step 4 says it, with the names one click away.

**More than one copy** (`copies`, `basis`)
* A finished copy stays known when another one is begun elsewhere (the last three). The steps rest on the first that is complete and fits the disk; the page
  shows the one that was begun last and names the other.

**The copy is not in its place** (`Whereabouts`)
* The place is not enough: the lists that lie there must be the ones of this job. A list only grows, so what it was when the job ended has to be its beginning
  (`ListMark`). Another disk's: look beside it for this disk's own lists (renamed in Finder), else it is an open point.
* If the disk with the copy is not plugged in, nothing is said about the copy ("away", never "gone"). A disk of the same name with another number is another
  one, or was erased.
* The files without their lists do not count: nobody can say whether they are all there, and the copier would copy everything anew. The button says so.
* If the folder is not there, “全部重拷” is offered but not put forward: putting the folder back is quicker, and the page notices it.
* Files missing in the copy are settled by name (`Names.mark`): another one missing asks again.

**What goes with the disk**
* Other volumes on the same hard disk are an open point: erasing means the whole hard disk. Another disk with the same label too: Disk Utility shows labels,
  not the place where macOS has mounted a disk ("NAME 1").

**Saved reports**
* Which report is the newest is written down with the disk (`KeptDisk.report`). Without that, the date of the file decides: the time in its name is that of
  the place where the Mac was.
* If the newest one cannot be read, the page says so and wants another check; an older one would tell of the disk as it was then.
* Before any copy, a saved report is thrown out when the free space is another one. Once a copy has begun it stays: macOS writes a little at every mount,
  and the last look comes anyway.
* A report without a key (older version) is always out of date.

**Stored results** (`硬盘记录/<UUID>.json` in the app's folder)
* "running" in such a file means: the app was gone in the middle of it. It is written down at the start, once a minute, and when the app is quit (as
  "stopped" then).
* Programs that run as the user notice by themselves that the app is gone. The check and the read-out, running as administrator, are started with
  `--while` and the number of the app's process, and end when it is gone. One of an older version does not: the next start of the app tells it to stop
  (its stop file is in the record), or else nothing could go on there - unless a second copy of the app is open, which may own it.
* One that cannot be read is put aside under another name, and the page says so. The disks that are there are searched for copies of this disk (their top, and
  the folders there); with one of them the copy goes on.
* Two disks with one number (one cloned from the other): nothing is stored or loaded for the second one, and if both are there when the app starts, for
  neither. The page says that the other one has to be unplugged first.
* What was settled with “看过了” belongs to the key of the disk and to the number or the names in the point: 6.3 MB settled does not settle 7 MB.

**Where a copy goes** (`JobPlace`)
* The lists say which disk they are about; the name of the folder is only a name. If a folder inside a copy was chosen, the one above the copy is taken:
  a copy in a copy would be taken for a part of it.
* Lists that do not name the disk (version 1.2.1, or a damaged note): some of their files are looked for on this one (`ListSample`). Those of a read-out
  cannot be looked for through the Mac: they are compared with the hidden files in the report.
* Version 1.2.1 did not write down where on the disk the files of a read-out were. The tool goes on in the same folder, but reads them all once more.

**The read-out needs the list of the copy**: without it nobody knows what the copy lacks. So the disk with the copy has to be there before the password is
asked for. If the list is lost, the page leads to step 2; a read-out that the person starts all the same gets what the Mac cannot see, and is made once more
when there is a list again (what was read is skipped).

**No permission** (EPERM on the disk itself): the way to the system settings is the main button only as long as macOS really refuses.
