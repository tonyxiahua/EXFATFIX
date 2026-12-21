# exfat-doctor 1.2.2: what `copy`, `verify`, `check` and `extract` are meant to do

macOS writes and reads folders beyond 16 TiB of an exFAT disk in the wrong place.  `check` finds that out from the raw device,
`copy` copies through the Mac's file system with a SHA-256 of everything that was read, `verify` reads the copy back,
`extract` reads from the raw device what the Mac does not show.

**The one rule: never say that all is well when something is missing or wrong, and never lose or overwrite anything without a
word.**  The source disk is only ever read.

Exit codes, all four: 0 all is well; 1 went to its end, but something is wrong, missing or not certain; 2 could not go on; 3 stopped.
Kinds of problems in capitals make a 1; kinds in small letters are worth knowing and do not.

## copy SOURCE DEST --log DIR [--tag T] [--report R.json] [--no-trash] [--no-xattrs] [--skip REL]... [--speed auto|duty|full] [--verify] [--forget-gone] [--progress-json]

### The source disk
* If it disappears, the copier waits for that same disk (volume UUID, else name, size and format; network shares: server and name)
  and goes on.  Trouble counts as a bad spot only when the disk was still there 3 s later (measured: for up to 1.6 s a disk that was
  pulled out still answers stat/listdir from memory, while reads give EIO at once).  If the disk is back without the folder for
  10 s, the copy ends (code 2).  The disk under another name: code 2 and the event "moved"; the app goes on there by itself.
  Another disk that is mounted inside the source and drops out: DIR_UNREADABLE for that place.
* 256 KiB that cannot be read are tried 3 times, then in pieces of 4 KiB; what stays unreadable becomes zeros: DAMAGED (code 1).
  Files of 32 MiB and more: in the first pass such a file is FAILED_READ and its good pieces are kept; the second pass tries
  again and then accepts the damage.  After 64 MiB in a row without one readable byte the rest is not tried any more: the file is
  DAMAGED, with zeros to its end, if anything before that could be read, else FAILED_READ.
* The whole source is gone through twice (failed items again, what was missed or has changed), more often if there was an
  outage or if something new went wrong, at most 6 times.  What could not be read in one pass and is not listed at all in the next is
  named: a disk that loses its folders must not look like one from which something was deleted.
* A file that changes while it is read is read again; if it goes on changing: FAILED_CHANGED.  What is written to the source after
  the last pass is not in the copy: the app makes one more check before it calls the disk safe to format.
* Damaged folders: the list of a folder that breaks off half way - what was listed is copied, the folder is DIR_PARTLY; a
  folder that leads back to one above it: DIR_LOOP, not followed; one name twice in a folder (the Mac gives the first one only):
  NOT_SHOWN for the other one.

### The copy
* Nothing in DEST is overwritten.  What is in the way and was not written by this copier, or was changed since, is renamed
  "NAME (原来就在这里的 1).EXT", unless its content is the same (then it is taken as the copy, and gets what it lacks).
* A complete copy is never replaced by a worse one, and never by size and date alone.  A newer version on the source replaces this copier's
  older copy; another file that has taken the name (camera cards that begin to count anew; told by the creation date, or by the content)
  does not: the old one becomes "… (旧的完整版本 1)" or "… (内容不一样的 1)", unless the same content lies in the copy under the name that this
  file has now: there it is read from the disk first.  A file that has become empty does not replace a copy with content (EMPTY_NOW, a note).
* A file whose number (first cluster, inode) is another one than before, or belonged to another path of the list, is read and compared
  although size and dates are the same: pictures of a sequence that were numbered anew, a card that was formatted and used again.
* A copy is taken as the person's own (YOURS, note changed_in_copy) only if it was complete and shows a new date.  Shorter than it
  was: "… (旧的不完整版本 1)" and copied again.  Unreadable: "… (读不出的 1)" and copied again.  Damaged and worked on: stays DAMAGED; if the
  source gives all of it now, the person's one becomes "… (改过的不完整版本 1)".  A copy that the last check found wrong is copied again; if
  what lies there has content of its own - more than the right content with holes - it is kept as "… (内容不一样的 1)".
* Tags, comments and colours that the person gave to the copy stay (column `marks`, note marks_differ).  If the disk does not give those of a copy
  at that moment (it is asked twice), that is not the same as "there are none": a copy that would have made room is kept under another name, one
  that is right already is left as it is, with the reason (note xattr), and the next run tries again.
* A folder that takes the name of a file copied before: the copy of that file makes room, "NAME (原来就在这里的 1).EXT", and is listed under the path
  that goes with this name (its old path ends with TAKEN).  With the old path any line about the folder - it is empty, it cannot be read - would be
  the last one, and no check would look at the copy of the file any more, although that can be the only one left.
* Files of 32 MiB and more grow in NAME.exfatdoctor_partial beside their place, with a record of the SHA-256 of every 8 MiB in
  DIR/T.partial/HASH.tsv.  When the copy goes on, every piece is read back from the disk and compared with that record.  Smaller
  files begin anew.  If such a file does not show up any more: HALF_COPIED.
* A file that could not be copied, or not completely, and is smaller now without being newer (a repair of the disk cut it off): SHRUNK.
* What could not be copied and is not on the source any more: GONE_UNCOPIED at every run, until the person says that it was deleted
  (--forget-gone).  What was copied, and neither the source nor the copy has any more: GONE_BOTH, once (not for links, empty files, Finder's
  own files, what has another name now, and content that lies elsewhere in the copy).  What is left out on purpose now
  (--skip, --no-trash) is no problem any more; a half of it that lies in the copy is named once (half_left).
* --forget-gone also settles what was copied with holes or by half and is not on the source any more.  What was read of it stays; the half of a
  large file gets a name with which it can be opened: "… (以前没拷完的 1)".  A copy with holes, and a half, of a file that has another name on the
  source now are only done with when the file is whole in the copy under its new name.
* exFAT dates without a time zone all move when the Mac is in another one.  As soon as one file has shown by its content that nothing but the
  dates has moved, no file counts as changed because of that, and older and newer versions are told apart with the dates moved as well.
  A file of which only the creation date has moved is read once and compared: it can have been saved again exactly that much later.
* Names that the destination cannot store or tell apart get another one, with a note; dates that it cannot store: the nearest
  one, with a note.  Hidden and locked marks, dates, extended attributes (with resource forks), links, the right to be run are carried over;
  what could not be is written down (column `lacking`), said with its reason and tried again by the next run (column `marks` then holds what the copy
  really has, so that a tag that was refused is not taken for one that the person took away); attributes added on the source later are brought
  along, also to the good copy of a file that cannot be read to its end any more.  On a disk that keeps attributes in "._" files (exFAT), such a
  file has none itself: macOS answers EPERM, and nothing is missing.  From exFAT/FAT (no permissions there) copies get 644, programs and
  scripts 755.  The owner can always read and write the copy.
* Every folder that a run comes to gets its dates and attributes once, whether something in it has changed or not.
* Finder's .DS_Store files are not checked against the list: Finder changes them by itself.
* The disk's Trash is copied under a name that Finder shows.  If macOS does not let the program look into it: trash_unread (`trashUnread`), or, if
  only this person's part of it can be seen, trash_partly, and `trashCopied` says how many files that were.
* Refused: DEST on the source disk, or around it; a place under /Volumes where no disk is mounted; **an exFAT disk larger than 16 TiB for
  anything that is written**: copy, lists, reports, results, test files; a second copy into the same DEST, or with the same log folder,
  while one runs; a list without source.json that does not fit the disk.  DEST on the same physical disk: a note.  A file over 4 GiB and a FAT32
  DEST: FAILED_WRITE before it is read.
* If DEST goes away or is full: code 2, and the next run goes on.  If the log folder cannot be written: code 2 before anything is copied.

### The lists in DIR
* T.manifest.tsv, only added to; the last line of a path counts.  16 columns: status size mtime birthtime src_ino sha256 relpath
  dst_relpath dst_mtime bad_bytes lacking mtime_ns fork stamp marks made.  (`stamp`: state of the copy on disks that have a ctime; -2: made
  within this second, so it is looked at once more.  `made`: the line that was written when this copy was made, "-": this one.)
  Version 1.2.1 wrote 8 columns, the Python tool 10 or 11; they are read, and a 1.2.1 copy can be gone on with: large files that it had resumed
  in the middle (copy.log says which) are copied again, all large ones if that log is missing.
  Status: OK DAMAGED SHORT SHRUNK SYMLINK DIR_EMPTY DIR_OK EMPTY_NOW YOURS FAILED_* DIR_* OVERWRITTEN_IN_COPY TAKEN GONE.  Names are escaped
  (\\ \t \n \r; bytes that are not UTF-8 as \xNN).  A line that was cut off by a crash is not counted.
* T.problems.tsv, written anew at the end: kind, reason, path.  Capitals: FAILED_STAT FAILED_OPEN FAILED_READ FAILED_CHANGED FAILED_WRITE
  FAILED_LINK FAILED_XATTR DIR_UNREADABLE DIR_PARTLY DIR_LOOP DIR_UNWRITABLE DAMAGED SHORT SHRUNK HALF_COPIED OVERWRITTEN_IN_COPY NOT_SHOWN GONE_UNCOPIED
  GONE_BOTH EMPTY_SOURCE.  Small: name_collision name_changed kept_aside changed_in_copy empty_now empty_folder_now dates flags xattr marks_differ
  not_regular_file partly_overwritten hit_on_disk trash_unread trash_partly same_disk exfat_over_16tib half_left skip_unmatched gone_both.
* T.errors.tsv: everything that ever went wrong, also what went well later.  T.result.json: how the run ended ("not finished" from
  before the first file), and how many lines the list had.  T.source.json: which disk and folder; a log folder is for one
  source only.  T.place.json: where the copy is; in another place nothing that the list says about it is taken on trust.  T.check.json: what
  the check found (see below).  T.progress.json, T.log.

### --report R.json (the check of that disk; must carry its UUID)
* Files whose content was overwritten are left out; if a copy of one was made before, it is named as wrong for as long as it lies there
  (OVERWRITTEN_IN_COPY).  Partly overwritten ones, and those into which the Mac wrote folder entries, are copied with a note.
* Files that the Mac may refuse to show ("doubtful"), and those that it cannot show ("hidden"), are looked for; what does not
  show up is NOT_SHOWN (code 1).  A hidden file counts as shown only if size and date are right; otherwise it is another one of the same name.
* All of that is kept in T.check.json: a later copy without --report goes by it too.  A new report takes its place.

## verify DEST --log DIR [--tag T] [--fresh]
* Reads from the disk, not from memory (msync/MS_INVALIDATE and F_NOCACHE).  Where macOS refuses that, or another program holds the file in
  memory, the number of files that may have come from memory is said (fromMemory); they are read again by the next check, unless that is so for
  more than a tenth of them.
* 0: everything that was to be copied is there and right.  1: something is wrong, missing, was never copied, is damaged, or the copy
  was not finished or its list has lost lines.  2: could not go on (the disk with the copy went away, an empty list).  3: stopped.
* Goes on after a stop.  Results (T_verify.verified.tsv: status size sha dst_relpath manifest_line state) belong to one line of the list, one
  place (T_verify.place.json) and, on disks that keep such a date, to the very state of the file (ctime; "m" before it: perhaps from memory).
  --fresh reads everything again.
* OK; DAMAGED: as it was copied, with the holes it had then; CHANGED: the person has changed the file since it was found right, no problem, it is
  said, and from then on it is the person's; SIZE_DIFF: shorter than it was copied although nobody is known to have worked on it, always wrong;
  MISMATCH, MISSING, READ_ERROR.  (A copy that the copier renamed, with its folder, is known by the line of its making: column `made`.)

## check DISK [--json FILE] [--md FILE] [--uuid UUID] [--flush] [--stop-file FILE] [--while PID]
* Reads the structure of the disk twice: where it is, and where the Mac looks for it (16 TiB too low); then gives every cluster to one file and
  compares that with the map of used space.
* 1 also for disks below 16 TiB whose records are damaged, also if space is marked as used and belongs to no file, and if not everything
  could be looked at (`incomplete`).  It says what it does not know, and does not guess.
* walkProblems: READERR DIRERR DIRCHAIN DIRBAD - a folder that was not read, or not completely; ENTRYBAD - the record of one item is damaged, its
  name impossible or there twice: it is listed and can be read out; LOOP - two entries for the same folder; DIRSUSPECT - odd, but nothing is known
  to be missing.
* What changes while the check runs is left out of the findings and said (`changedMeanwhile`): then check once more.
* `contentKey`: tells one state of the disk from every other (places, sizes and dates as they stand on the disk, so the time zone of the Mac does
  not matter).  The app goes by it only if the check saw everything.  `createdUTC`: which of two reports is the newer one.
* --flush: macOS first writes what it still holds in memory for this disk.  For the last look before a disk is erased; never done on an exFAT disk
  larger than 16 TiB, where every write can do harm.

## extract DISK DEST --log DIR [--copied LIST] [--trash] [--path REL]... [--uuid UUID] [--stop-file FILE] [--while PID]
* Reads what the Mac cannot see; with --copied (the list of the finished copy) also everything else on the disk that the copy lacks.
* Dates without a time zone are read in the zone of the Mac, so in another one they do not fit the lists any more.  A step of whole quarters
  of an hour that at least three such files show (same path, same size) counts as no difference, for the list of the copy and for its own.
* Capitals: NOT_FOUND DIR_UNREADABLE DIR_UNWRITABLE FAILED_READ FAILED_WRITE DAMAGED SHORT ENTRY_DAMAGED COPY_NOT_FINISHED COPY_OTHER_DISK.  Small:
  skipped_overwritten same_folder disk_incomplete place_free unclaimed length_doubtful name_collision name_changed kept_aside dates same_disk.
* ENTRY_DAMAGED: the file was read, but a person should open it: a few bytes of its name, date, size or place may be wrong.  1 at every run.
* A complete earlier result stays and counts, even if the place on the disk has got worse since.  What is incomplete is tried again at every
  run as long as more can be had.
* Two files that share a place are both DAMAGED: at least one has wrong content there, and the disk does not say which.
* Keep the report and the log folder of the first read-out: what was overwritten, a later check alone may not see any more.

## Known limits, not bugs
* Hard links become separate files; sockets, pipes and devices are noted, not copied; ACLs, owners and other permissions are not carried
  over; holes in sparse files are filled; compressed files are copied uncompressed.  Marks that are set on an exFAT source after it was
  copied (hidden, locked) are not brought along.
* Two disks without a UUID, of the same name, size and format, cannot be told apart.
* A copy that somebody has given another modification date counts as that person's from then on.  If a byte of it goes wrong later, verify says
  CHANGED, not MISMATCH (the list does not keep the date at which it was last found right).
* A small half-written file (.exfatdoctor_partial) stays where it is if the person renames its folder in the copy after a stop; it does no harm.
* On HFS+ a file that is saved twice within one second with the same size cannot be told apart from the first version.  On exFAT a file that is
  changed in place, with the same size and both dates put back, cannot be seen.
* Waiting is slow on purpose: about 1 s for every unreadable thing and pass, 3 s each if nothing else on the disk can be read.
* A very long unreadable stretch takes long (5 MB about 40 s per pass); the copy can be stopped at any time.  Healthy files are not taken first.
* After a power cut the last lines of a list are trusted by size and date; verify finds a wrong content.
* check: boot sector checksum, second FAT and map (TexFAT), and entries that were changed together with their checksum are not noticed.  A
  folder that Windows made beyond the line, and of which not one entry is whole, looks like one that the Mac made there.
* Really mounted exFAT disks beyond 16 TiB with the live macOS driver were checked, copied and read out in two rescues, and real folders of one were
  copied with this version and compared with the checksums of the rescue; but the faults of that driver were not reproduced on purpose.
