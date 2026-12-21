# 1.3 视频修复：独立检查的 81 条（全部由第二人核对过）

每条：问题 / 在哪 / 会怎样 / 核对人怎么看 / 核对人自己的证据 / 建议改法（以核对人的改法为准，原检查人的改法只作参考）。

ID 同 review_result.json。a、b、c 是核对人；补丁在 work/verify_a/fixes.diff、work/verify_b/out/all_fixes.diff、work/verify_c/out/patches/{core,page}.diff。

| ID | 级别（核对后） | 问题 |
|---|---|---|
| 56 | data_risk | The page presets the broken video's own folder for the result, so the repaired file is written into the free space where the missing end may still lie. |
| 1 | bad_result_called_good | DJI: behind an overwritten place the program takes pictures and sound of ANOTHER recording for this one's and never says so. |
| 2 | bad_result_called_good | iPhone with a spare index: index pieces of another recording are believed, so foreign, torn and nonsense pictures go into the result and the program reports full success. |
| 3 | bad_result_called_good | DJI action camera: a recording whose own sound has gaps comes out with the sound up to 31 s ahead of the picture and is called faultless. |
| 4 | bad_result_called_good | An empty (zero-filled) end is never mentioned: half of the recording can be missing and the result is called faultless. |
| 5 | bad_result_called_good | iPhone ProRes repaired with a reference: pictures of another recording are put in, and the rest of a torn picture is played as seconds of noise, partly with exit 0. |
| 6 | bad_result_called_good | iPhone with a spare index: a wiped stretch in the middle is put into the result as pictures and sound, with exit 0 and no hole reported. |
| 7 | bad_result_called_good | 1080p ProRes: a hole of 1 MiB is taken for silence, the sound is 0.8 s late up to the end, and the result is called faultless. |
| 8 | bad_result_called_good | iPhone ProRes: a reference with the same pictures but another sound format is accepted, even chosen by the program itself, and picture data are played as noise with exit 0. |
| 9 | bad_result_called_good | DJI H.264: a reference with another bit depth is accepted, even chosen by the program itself; the whole result has false colours and is called faultless. |
| 10 | bad_result_called_good | DJI recording whose first piece is overwritten: a reference with another frame rate or picture size is not refused, and the result plays at the wrong speed. |
| 14 | bad_result_called_good | In repaired iPhone HEVC clips the last three pictures in front of every key picture cannot be reached by a jump or used as the start of a cut. |
| 15 | bad_result_called_good | The sound of repaired iPhone clips comes 47.9 ms too early in Apple's programs. |
| 16 | bad_result_called_good | The repaired clip takes its rotation from the reference, so it can lie on its side or stand upside down and is still called good. |
| 17 | bad_result_called_good | An iPhone ProRes clip repaired with a reference of another sound layout gets full-scale noise as its sound and is called good. |
| 18 | bad_result_called_good | The colour marks of the ProRes reference are written into the repaired clip although every picture says its own. |
| 19 | bad_result_called_good | When the DJI camera itself lost pieces of sound, the repaired sound runs ahead of the picture by seconds and the result is called good. |
| 20 | bad_result_called_good | A DJI H.264 clip repaired with a reference of another bit depth gets completely wrong colours without a word. |
| 26 | bad_result_called_good | When the rest of the file is nothing but zeros, the page says "修好了，逐帧检查没有错误" and the command line says "修好了" with exit code 0; neither mentions the empty part, although the program has noticed it. |
| 27 | bad_result_called_good | A broken video that changes while it is being repaired is not noticed: exit code 0 and "修好了" with only part of the pictures, or with another file's data. |
| 36 | bad_result_called_good | One damaged block in an iPhone ProRes picture smaller than about 1.1 MB turns the picture into seconds of noise in the sound track, and the program says 修好了. |
| 37 | bad_result_called_good | Damage before or over the first piece of sound of an iPhone ProRes recording leaves the sound of the whole recording out of step with the picture. |
| 38 | bad_result_called_good | Black or very dark pictures of an undamaged ProRes recording are thrown out and played as noise. |
| 39 | bad_result_called_good | The gap in front of a spare index is taken for sound without any check: the program crashes, or puts up to 13 s of picture data into the sound. |
| 49 | bad_result_called_good | A 10-bit H.264 drone clip repaired with an 8-bit reference (or the other way round) comes out in wrong colours, and the page says it is good. |
| 50 | bad_result_called_good | An iPhone ProRes clip repaired with a reference whose sound is stored differently gets noise instead of its sound, and the page says it is good. |
| 51 | bad_result_called_good | With a reference that has no sound the repaired video loses all its sound, and the page does not say so. |
| 52 | bad_result_called_good | A partial result of the old way turns into '修好了，逐帧检查没有错误' as soon as the broken video is moved, trashed or its disk ejected. |
| 53 | bad_result_called_good | When the rest of the broken file is empty, the page says '修好了' and does not mention that the greater part is missing. |
| 54 | bad_result_called_good | Pictures of another recording that lie behind the own ones are put into the repaired video, and the page presents them as the intact rest. |
| 71 | bad_result_called_good | The sound of a whole iPhone ProRes film is up to half a second out of step when the beginning of the file is overwritten, and nobody is told. |
| 72 | bad_result_called_good | In an iPhone 1080p ProRes clip without a spare index, a zeroed picture is taken for a piece of sound; all sound behind it is 0.8 s late and the result is called good. |
| 74 | bad_result_called_good | A reference with another colour depth is accepted without a word; an H.264 clip then has wrong colours and is called repaired. |
| 43 | crash_or_hang | One damaged or hostile length (64 bit, within 8 of 2^64) in a chosen video or in any neighbour in its folder ends the whole window program. |
| 57 | crash_or_hang | The page asks the disk on the main thread at every drawing, so a disk that does not answer freezes the window, the button '停止' included. |
| 11 | fails_needlessly | iPhone: when the first bytes are lost, the program says there is no spare index, although it is there and would restore almost everything. |
| 58 | fails_needlessly | A reference that is gone stays chosen after '修另一个'; the repair fails and the only buttons lead into the same failure again. |
| 59 | fails_needlessly | If the checking helper dies, a good repaired file is put into the trash with '修出来的文件打不开，里面没有能播放的画面。' |
| 12 | wrong_words | The sentence '有 N 小段声音认不出来' appears for recordings without any sound, and also when pictures are lost. |
| 22 | wrong_words | The page says 'a few small pieces have no sound, all other sound is there' although nearly all or all of the sound is missing. |
| 30 | wrong_words | After Control-C clip-info goes on and gives false answers for all the remaining videos, with exit code 0 instead of 3. |
| 31 | wrong_words | clip-info with a reference that does not exist or is empty says "用这段参照视频可以重建不了"-style failure ("用这段参照视频重建不了") with exit code 0, instead of saying that the reference cannot be read. |
| 32 | wrong_words | After every stop the page says "没写好的文件已放进废纸篓", but with the new way there is usually nothing in the Trash. |
| 40 | wrong_words | A lost picture is reported as lost sound ('有 1 小段声音认不出来，别的声音都在'). |
| 60 | wrong_words | After '停止' the page says '没写好的文件已放进废纸篓' although nothing was put there. |
| 61 | wrong_words | The page and the guide promise 'Atomos Ninja 能修好', but most H.265 recordings of these recorders give 1 to 12 pictures. |
| 62 | wrong_words | An ordinary iPhone video without a spare index is called '可以试着修' and then '换个参照视频再试', although the guide says it cannot be repaired. |
| 63 | wrong_words | A red '没修出来' stands above '修好的视频已经存好，但逐帧检查没能开始'. |
| 64 | wrong_words | Stopped during the check, the page calls the file '修好的视频' although it already knows that a third is missing. |
| 75 | wrong_words | The page and the guide say that Atomos Ninja recordings can be repaired, but H.265 of the Ninja V+ and ProRes RAW give one picture or none. |
| 76 | wrong_words | The guide says that step 1 shows size and frame rate for iPhone videos; for ordinary iPhone videos it shows neither. |
| 77 | wrong_words | clip-info says 8 bit for most Pocket 3 recordings although they are 10 bit. |
| 78 | wrong_words | Chapter 7 of the guide sends found pieces of Sony and Atomos recordings to rebuild-index --piece, which cannot read them. |
| 13 | minor | ProRes: a good piece of sound of 0.5 s next to a hole is replaced by silence, and the report does not say so. |
| 21 | minor | The recording date of repaired DJI clips is off by one hour, or by 15 to 16 hours, when the camera's clock ran in another time zone than the Mac. |
| 23 | minor | The focal length of the reference is written into the repaired iPhone ProRes clip. |
| 24 | minor | The start timecode of Final Cut Camera clips, and without a spare index also place and camera notes, are gone without a word. |
| 25 | minor | The spatial sound track of new iPhones keeps its marks for jumping only for the first ten seconds. |
| 28 | minor | If the temporary name gets taken while pictures are still being looked for, the page moves that file, which it did not make, into the Trash. |
| 29 | minor | clip-info cannot be stopped while a read hangs: Control-C, TERM and closing the terminal have no effect. |
| 33 | minor | rebuild-index writes under the final name from the start, so a forced end leaves a half file called OUT, in text mode without a word, and the next run is refused because of it. |
| 34 | minor | That OUT already exists, or that its folder is missing, is only told after the whole broken video has been searched. |
| 35 | minor | On the command line up to half a second lost at the start or end is not mentioned and gives exit code 0, although the JSON line and the page report it. |
| 41 | minor | When the rest of a DJI recording is empty (zeros or 0xFF), the progress stands still for up to minutes and Stop takes 15 seconds. |
| 42 | minor | With --piece --start N, where N is no multiple of 16 KB, the second sound track is wrong everywhere and the program says 修好了. |
| 44 | minor | A spare index that notes one common size for all pictures crashes the program as soon as pictures follow behind it. |
| 45 | minor | An edit list near 2^63 in the spare index crashes the program. |
| 46 | minor | An address just below 2^64 in a fragment of the spare index passes the check, and the new file with that address is called 修好了. |
| 47 | minor | Small made files can cost minutes of computing or gigabytes of memory, without progress and with Stop needing 15 seconds. |
| 48 | minor | rebuild-index reads only the first 'mdat': of a recording interrupted while Apple's writer was working it saves the first part and says 修好了. |
| 55 | minor | The direction of the picture (upright or turned) is copied from the reference, so a good repair can lie on its side and nobody says why. |
| 65 | minor | '换一种修法再试' does nothing visible when the folder cannot take the file any more; the page only flips to '没修出来' without a reason. |
| 66 | minor | After '修另一个' the warning '两个文件的类型不一样' is skipped, because it is drawn only in step 2 and step 1 now leads straight to the repair. |
| 67 | minor | A 0-byte file chosen while another video is still being looked at leaves '正在看这个视频…' spinning forever. |
| 68 | minor | For iPhone ProRes without a spare index the progress bar runs to 98 %, falls back to 0 and runs again. |
| 69 | minor | The guide says that iPhone videos show size and rate in step 1; only ProRes ones do. |
| 70 | minor | A refused ProRes reference can be explained with two equal sizes ('坏的是 3840 × 2160，这段是 3840 × 2160'). |
| 73 | minor | A repaired clip is turned the way the reference was filmed, not the way it was filmed itself, and the page says it is repaired without errors. |
| 79 | minor | Appendix C claims more than the logs show: the 37,000 random cases ran on small made-up files, and the big totals are added up over several builds. |
| 80 | minor | A ProRes export from a Mac without sound is taken for an iPhone recording and needs one extra failed round. |
| 81 | minor | The self-test does not notice 31 of 45 deliberate mistakes in the new code, among them holes that are not reported, wrong speed and overwritten files. |

## 56. The page presets the broken video's own folder for the result, so the repaired file is written into the free space where the missing end may still lie.

- **级别**：data_risk（检查人原来写 data_risk），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:984-990
- **会怎样**：A file about as large as the broken one is written to the same disk or card. README.md:12 says '绝不往有问题的盘上写任何东西', guide section 7 says that the data of truncated files often still lies in the free space, that results belong on another disk and that the missing part of a truncated video can be looked for there; section 4.7 names pulled cards, first aid and chkdsk as the causes. The page gives no word of caution; only exFAT disks over 16 TiB are refused.
- **多常见**：Everyone who repairs straight from the card or disk on which the video was cut off and does not change the folder.
- **检查人的证据**：$W/bin/pagetest3 broken=$W/media/turn/DJI_0004.MP4 look step=3 say=D0 png=default_dest -> dest = the broken video's folder, notReady=-, '开始修复' can be pressed at once (png/default_dest.png). I saw the preset; that the write really hits leftovers was not tried (it would need a disk image). Same preset in 1.2.2 (VideoRepair.swift:782-786 there).
- **核对人怎么看**：The page fills in the broken video's own folder and shows only its name, so one click writes a file of about the same size into the free space of the card. README.md:12 and SOP.md:346 forbid exactly that, and SOP.md:350 sends the technician to that free space to look for the lost end. Section 4.7 does not warn. The same preset was in 1.2.2, so it is no regression.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b55.py (part 56): no folder chosen -> destination is the broken video's folder, the repair can be started at once (V/png/b56.png). That a write really hits the leftovers was not tried; it would need a real card or a disk image.
- **改法（核对人）**：VideoRepair.swift:984-990: no preset when the broken video's volume is exfat or msdos; clear an earlier preset there too. In step 3 show a notice "存到别的盘：丢掉的那段可能还在这张卡上，先别往上面写。" while no folder is chosen or the chosen one is on the same volume (brokenVolume, brokenOnCard and cardWarning in page.diff). One sentence in SOP.md step 3 (line 204). Only a warning, no refusal: somebody may have no other disk. Tried with a pretended file system in my harness: exfat and msdos ask, HFS+ still fills in the folder. Test again on a real exFAT card.
- **改法（检查人，参考）**：Do not preset a folder on an exFAT/FAT volume that holds the broken video; ask for another disk with one sentence why ('这个盘上可能还有丢掉的后半段，别往上写').

## 1. DJI: behind an overwritten place the program takes pictures and sound of ANOTHER recording for this one's and never says so.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:285-313 (288, 301, 307: every group of the right form is believed, nothing compares it with the one before) and 425-429 (report); words: src/Sources/ExFATDoctorApp/VideoRepairView.swift:562, 568, 605
- **会怎样**：The broken file keeps its full size, but from some cluster on it holds another recording of the same camera. The new file first shows the user's recording and then, without any mark, the other one with its sound. framecheck finds nothing, because both halves are good video. The report names at most a fraction of a second at the join. Page: '修好了，有几小段没声音', or '只修出一部分 … 修出来的这段能正常播放。' with '中间约 0.2 秒坏了，画面直接跳到后面完好的地方'. The exit code was 1 in every trial (because of the end or a piece of sound), never 0, but nothing says that what follows is another recording. Pictures with other settings and of other DJI cameras are taken too (vertical, 10 bit, 23.976 fps, action camera, drone); then players stop at the join.
- **多常见**：This is the damage the exFAT problem leaves on a disk full of recordings of one camera, the main purpose of the program. Nearly every DJI file whose end was overwritten by another DJI file is affected.
- **检查人的证据**：F = <review>/work/find, scripts run as: cd / && nice /usr/bin/python3 -I -B F/SCRIPT ARGS. (a) packaged program: foreign_real.py 1331 1332 1333 69206016 69206016 150000000 (line 1331, from byte 69,206,016 on line 1332): exit 1, '570 帧，9.51 秒，没有声音 // 有 1 小段声音认不出来'; 306 of the 570 pictures are line 1332's; framecheck 570 pictures, 0 errors. (b) dry_check.py (line 597, from byte 25,690,112 on line 608, reference 1526): 52 of 188 pictures and 41 of 124 pieces of sound are foreign; report only 'about 0.2 s at 2.3 s'; framecheck 0 errors. (c) 131 random trials (foreign.py: F/f_end1.jsonl, f_mid1.jsonl with the packaged program; foreign_dry.py: fd_mavic, fd_small, fd_other.jsonl): 107 results contain foreign pictures (end overwritten 36 of 40, middle 20 of 40, drone 12 of 12, 720p 24 of 24, other settings or cameras 15 of 15), up to 82 % of the result; in 39 of them no hole is reported at all. (d) foreign_real.py 597 2484 1526 28573696 77856768 50000000: pictures of a vertical clip inside a horizontal one, framecheck 104 errors.
- **核对人怎么看**：I could not refute it. Nothing in the loop compares a group with the one before it, so pictures and sound of another DJI recording behind an overwritten cluster become part of the user's film. The report names only a fraction of a second at the join, and framecheck finds nothing because both halves are good video. The exit code was 1 every time, but the words are wrong: '修出来的这段能正常播放' and '中间约 0.2 秒坏了'. Line 1331, which has no sound at all, even gets '修好了，有几小段没声音'. SOP.md:209 promises a jump to the intact part behind. This is the damage the app is made for.
- **核对人的证据**：P = <review>/work/verify_a. Packaged program, P/v1_foreign.py and P/w21.py. Line 597 with line 608 from byte 25690112 on, reference 1526: exit 1, 188 pictures = 136 own + 52 of line 608, framecheck 0 errors. Line 1331 with line 1332 from 69206016 on, 150000000 bytes, reference 1333: exit 1, 570 pictures = 264 own + 306 of line 1332, framecheck 0. Code: IndexRebuildRun.swift:285-313. Guard looked for: none. The way out exists: all 545 DJI recordings carry the camera's clock in the note (3.1.2), and it follows the index to within 0.107 s over the whole clip (P/v1_clock.py).
- **改法（核对人）**：Built and tested: Notes.clock and step 1b in <review>/work/verify_a/fixes.diff. (1) group(): keep clock (3.1.2, microseconds) and picture number (3.1.1) of the first note. (2) Behind the search loop, only if every group has a clock, cut `found` into rows wherever this fails: let t = b.clock! - a.clock!; return t > 0 && (t < 2 + 2 * perByte * Double(b.at - a.end) || abs(t - (b.count - a.count) * beat) < 0.3 + 0.01 * t). (3) The user's row is the first one if the file starts with it, otherwise the longest. Add later and earlier rows only if the clock goes on from what is kept. Drop the others with their sound and report them as a hole or a lost end. Result: 597 keeps its 136 own pictures and says '结尾约 1.4 秒没能找回'; 1331 keeps its 264 and says 5.1 s.
The reviewer's version (a test inside the loop against the last accepted picture) BREAKS a case: if the foreign part is at the start, everything behind it is thrown away. His own build on 1331 with its first quarter out of 1332 keeps 133 foreign pictures, loses all 420 own ones and reports 519349 s lost; on 597 it keeps 25 foreign ones instead of 140 own (P/w3.py).
Limit that stays: if the file begins with the very START of another recording, that one is taken for the user's and the own rest counts as lost (before, both were mixed). The report should say in words that another recording follows, and at which byte, so that --piece --start can fetch it.
Test again: genuine cuts (done, 160 DJI cuts identical to before), foreign start/middle/tail, missing clusters and a doubled part (done: w2.py, w21.py, w27.py). The self-test's made-up DJI clips have no clock: SampleRecordings must write 3.1.1/3.1.2 and needs one check with a foreign second half.
- **改法（检查人，参考）**：Every djmd note holds the camera's clock (field 3.1.2, microseconds since the camera was switched on); the program reads the note but not this number. Believe the next group only if its clock is later than that of the last accepted picture, by less than about 2 s plus twice the time the bytes in between can hold; otherwise treat it as foreign: break, search on, report. Checked on all 545 DJI recordings here (clock_raw_sum.py): the clock steps from picture to picture exactly as the index does (0.02 ms), and only 0.3 % of all pairs of recordings have starting clocks closer than 1 s. Do NOT use the picture number (3.1.1) as a constant: it skips up to 249 in genuine recordings. Tried in my copy (make_fix.py, make_fix2.py, make_fix3.py, EXP_FIX=1; log fix3_all.log): 122 trials, 95 with foreign pictures before, 0 after; own pictures are lost only up to the next key picture behind the foreign part (6 trials); 7 undamaged recordings with 66,822 pictures unchanged. The foreign bytes behind the last own picture must then not be subtracted in line 418, or the estimate of the lost end is wrong.

## 2. iPhone with a spare index: index pieces of another recording are believed, so foreign, torn and nonsense pictures go into the result and the program reports full success.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:1091-1108 (OwnIndex.find) and 1128-1140 (walk); fromOwnIndex (184 ff.) never looks at the data the index names; src/Sources/ExFATCore/MovieIndex.swift:330 (the offsets are absolute)
- **会怎样**：When the later part of the file holds another iPhone recording, its 'moof' pieces (in ProRes even its 'hoov') are added to this recording's index. Their offsets are absolute places of the OTHER file, so they point into this recording's own data (nonsense) or at foreign pictures. Exit 0, '修好了', no hole, no lost end. The guide says that only 0 means 'all good'. framecheck notices it, then the page says '修出来了，但有错误 … 其余部分能用', but not that a large part is another recording.
- **多常见**：Every iPhone recording longer than about 10 s whose later part was overwritten by another iPhone recording: the typical exFAT damage.
- **检查人的证据**：F = <review>/work/find, packaged program. (a) foreign_own.py 3061 3057 67108864 67108864: exit 0 '修好了：avc1 1920×1080，1854 帧，61.81 秒，声音 61.88 秒', nothing reported; really 1055 own pictures, 561 of line 3057, 102 torn, 136 pointing to wrong places, 132 own ones lost; framecheck 1925 errors from 29.98 s on. (b) foreign_own.py 3061 3057 78643200 77594624: exit 0, 2154 pictures, 697 nonsense, 121 torn, own pictures from 67 s on shown 13.2 s too late. (c) H.265: foreign_own.py 3139 3146 134217728 134217728: exit 1 but only '结尾约 7.9 秒没能找回'; 895 of 2739 pictures foreign, 53 nonsense. (d) ProRes: foreign_own.py 3166 3167 268435456 268435456 end 734003200: exit 0 '244 帧，10.17 秒' with none of its 67 own pictures, 149 foreign, 95 nonsense. (e) 24 random trials (F/fd_own.jsonl): 21 with wrong pictures, 12 of these exit 0 with nothing reported, up to half of the pictures.
- **核对人怎么看**：OwnIndex believes every 'moof' that can be parsed and whose places lie inside the file. Neither the number of the fragment nor the place right behind the previous one is checked, nor whether the named bytes are pictures. The command line then says exit 0 '修好了'; by SOP.md:334 only 0 means everything is fine. The page is less wrong: framecheck runs there and the title becomes '修出来了，但有错误', but it still says '其余部分能用' although much of it is another film or nonsense.
- **核对人的证据**：P = <review>/work/verify_a, P/w7.py 2 (packaged and fixed). Line 3061 with line 3057 from byte 67108864 on, same place: exit 0, 1854 pictures = 1055 own, 561 foreign, 236 nonsense, 2 torn; sound up to 3.27 s off; framecheck 1925 errors. Own part up to 78643200, foreign from 77594624: exit 0, 815 of 2154 pictures nonsense, 6725 errors. ProRes 3166 with 3167 from 268435456, size 734003200: exit 0, 244 pictures, none of its own 67. Code: IndexRebuildRun.swift:1091-1108 and 1128-1140.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). In OwnIndex.find: guard more.add(fragment: b, at: at), inside(more, start, at), likely(more, after: index), belongs(more, after: index, from: end, to: at), number(b) > last else { continue }. The same belongs() in walk(). belongs(): every chunk the fragment adds starts at or behind the end of the box before it, and the last sample ends in front of the fragment with less than 64 KiB in between. Plus the check of every picture while copying (see id 6).
Result: foreign part at another place: only the 1200 own pictures and a lost end. Foreign part at the same place: exit 1 with a 10 s hole, but 397 foreign pictures stay, because their places fit and nothing in the file says whose they are. So the report must say in words that what follows a hole can be another recording. ProRes at the same place: 95 bad pictures counted, exit 1.
Test again: genuine phone recordings with many fragments (done: 74 cuts with about 454 fragments identical, w20.py), a recording with one damaged fragment (the ten-second gap must stay), and the author's fuzz (done with an earlier state of the fixes that already held this part: 1632 cases, 0 wrong).
- **改法（检查人，参考）**：Accept a 'moof' only if its data begin right behind the hoov/moof before it (exactly 16 bytes in all 130 joints of 26 genuine H.264/H.265 recordings, below 16 KB in the ProRes ones: seams_all.py, seams_all.log), its number is larger than the last one, and the pictures it names are pictures (NAL lengths add up to the size; ProRes: 'icpf' with the same size). Where that fails, leave it out and report the stretch as a hole or as the lost end.

## 3. DJI action camera: a recording whose own sound has gaps comes out with the sound up to 31 s ahead of the picture and is called faultless.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:373-410 (380: only a stretch behind a break is placed by its pictures; the first stretch is laid piece after piece)
- **会怎样**：Some recordings of the action cameras have many gaps in the sound, which the camera writes into its index. Without the index the program lays all pieces of sound without gaps. From the first gap on the sound runs ahead of the picture, more and more. Exit 0, no hole, no bad sound, framecheck 0 errors: page '修好了，逐帧检查没有错误'.
- **多常见**：2 of the 19 action camera recordings here (lines 1267 and 1269; together 7.8 s and 35.7 s of gaps, gaps_all.py), none of the 490 of the pocket camera. The author used both, but the first gap comes after 73 s and 126 s, so shorter pieces do not show it.
- **检查人的证据**：F = <review>/work/find. t2_soundgaps.py 1267 1275 0.97 (packaged program): exit 0 '修好了：hvc1 3840×2160，12992 帧，108.37 秒，声音 102.12 秒'; sound early by 0.1 s at 73 s, 0.5 s at 80 s, 2.1 s at 89 s, 4.1 s at 99 s, 6.5 s at the end; framecheck 12992 pictures, 0 errors (fc_1267.log). soundgaps_dry.py 1269 10 0.97 (sg1269.log): exit 0, 232.9 s of pictures, 202.1 s of sound, early by 0.34 s at 126 s, 7.6 s at 167 s, 15.1 s at 192 s, 31.4 s at the end.
- **核对人怎么看**：Sound is laid end to end and tied to the pictures only at a break (line 373: 0 + breaks + unheard). If the camera itself dropped sound, everything behind it moves forward, and nobody compares the two lengths. Exit 0 and the page says '修好了，逐帧检查没有错误'. It hits 2 of the 508 DJI recordings with sound here, both of the action camera.
- **核对人的证据**：P = <review>/work/verify_a. Line 1267 cut at 97 %, reference 1275, packaged program: exit 0, picture 108.375 s, sound 102.123 s; sound early by 0.107 s at 70 s and 6.997 s at the end; framecheck 0 errors. Line 1269: I ran only the fixed program (P/w4.log); the 31 s before the fix is the reviewer's number. P/v3_sim2.py over all 508 DJI clips with sound: only 1267 and 1269 have such gaps.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a, before the loop over `starts` in fromGroups). For each stretch: late[j] = number[s.after] * picture - momentsBefore * piece. Begin a new stretch at j when the smallest of late[j ..< j+100] is more than 0.1 s above the smallest of the last 20 to 100 values, and count badSound += 1. Everything else then goes the way of a break, so silence is laid.
Result: 1267: exit 1, 108.50 s of sound with 6.38 s of silence, in step within about 0.1 s (0.6 s only in the last 0.45 s). 1269: exit 1, 233.07 s of sound for 232.93 s of picture.
The reviewer's plain 0.1 s threshold would BREAK good clips: the last pieces of lines 6, 7, 8, 9, 11, 12 and 13 come about 1 s late anyway and would get about 1 s of false silence; that is why 100 pieces have to agree. His safety net (sound and picture differ by more than 1.5 s = not good) is a right and cheap first step.
Test again: all DJI clips with sound must be unchanged except these two (simulated for 508, run for real on 160 cuts).
- **改法（检查人，参考）**：Place every stretch of sound by its pictures, not only those behind a break: start a new stretch (silence in between, as behind a break) when number[s.after]*picture - table.count*piece moves away from the median of 'lately' by more than its usual spread, about 0.1 s. Safety net for all three ways: when sound and pictures of the new file differ by more than 1.5 s, do not report success (largest difference in 959 right results: 1.25 s, length_rule.py).

## 4. An empty (zero-filled) end is never mentioned: half of the recording can be missing and the result is called faultless.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:72 and 85 (blankAtEnd switches the estimate of the loss off); src/Sources/exfat-doctor/main.swift:533-540 and src/Sources/ExFATDoctorApp/VideoRepair.swift:732-754 (neither looks at blankAtEnd)
- **会怎样**：If everything behind some place is zeros, the program sets blankAtEnd and lostAtEnd = 0. No text and no page uses blankAtEnd, so the user reads '修好了，逐帧检查没有错误' and exit 0, although the file was much larger than what came out. The guide names stretches wiped to 0 as one of the marks of the 16 TiB problem.
- **多常见**：Files whose end was wiped to zeros (exFAT damage, copies broken off into a file that already had its full size). A camera that lost power may also leave empty room that was never filled, so it cannot always be known whether something is lost, but the user has to be told.
- **检查人的证据**：F = <review>/work/find, packaged program. zero_end.py 597 1526 0.4: 61 % of the file is zeros, exit 0 '修好了：hvc1 3840×2160，96 帧，1.60 秒，声音 1.11 秒' (the recording has 3.34 s), JSON blankAtEnd true, framecheck 0 errors. zero_end.py 1334 1331 0.5: exit 0, 5.96 of 11.98 s. zero_end.py 3170 3175 0.3 .MOV: exit 0, 1.08 of 3.5 s, and the half empty last picture is kept as a whole one (framecheck 1 error). With a spare index it is right: zero_end.py 3061 - 0.5: exit 1, 38.5 s said to be lost, really 38.6 s. grep for blankAtEnd in src/Sources: set and declared, used nowhere.
- **核对人怎么看**：blankAtEnd is found (line 72) and then used only to leave the lost end out of the count (line 85). Neither the command line nor the page says it, and the guide has no word about it. Not counting it as lost is sensible, because a camera can reserve room it never fills. But the user must hear it: after a broken-off copy half of the recording can be missing under the title '修好了，逐帧检查没有错误'. 1.2.2 was silent too.
- **核对人的证据**：P = <review>/work/verify_a, P/w21.py and older scripts. Line 597, reference 1526, zeros from 40 % on: exit 0, 95 pictures, 1.58 s, not a word about the rest, framecheck 0 errors. The same with 1334 (reference 1331, 50 %) and 3170 (reference 3175, 30 %). Line 3061 with a spare index is told correctly. I searched docs/SOP.md for it and found nothing.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). report.blank = Double(dataEnd - draft.end) * perByte when blankAtEnd. main.swift prints '文件后面是空的，那里还放得下约 %.1f 秒：如果当时录得更久，那一段已经没有了' and exits 1 when blank >= 0.5. On the page a hint: '文件后面是空的，那里还放得下约 …。如果当时录得更久，那一段已经没有了。原盘还在的话，重新拷一次再修。'
I would not call it '只修出一部分' as the reviewer proposes: with reserved room nothing is missing, and the title would then be untrue. Title as now, plus the hint. Add one line to SOP 4.7.
Test again: an empty end in all three ways (DJI, ProRes by borders, spare index), and that a plain cut does not trigger it (done).
- **改法（检查人，参考）**：Say it: '文件后面 X MB 是空的（按前面的码率约 Y 秒）；如果当时录了更久，那一段已经没有了', with Y = blank bytes times seconds per byte, as a warning (.partial, exit 1) when Y is more than about 1 s.

## 5. iPhone ProRes repaired with a reference: pictures of another recording are put in, and the rest of a torn picture is played as seconds of noise, partly with exit 0.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:543 and 555 (a gap up to 1 MiB longer than the sound still counts as ordinary) and 617-670 (everything in such a gap is taken for sound)
- **会怎样**：From some place on the file holds another ProRes recording of the same size. The program goes on with its pictures. The rest of the picture torn at the join lies in a gap that is still 'ordinary', so its bytes become sound: seconds of noise, and everything behind is out of step. Often nothing at all is reported.
- **多常见**：Only ProRes files without a usable spare index (shorter than about 10 s, or of the camera app that writes none: lines 3014, 3031), overwritten by another ProRes recording of the same size.
- **检查人的证据**：F = <review>/work/find, packaged program. foreign_pr.py 3175 3166 3170 201326592 505413632 end 340000000: exit 0 '92 帧，3.83 秒，声音 6.08 秒', nothing reported; 37 pictures are line 3166's, 1 is torn, about 2.6 s of picture data are played as sound. Same with Y = 503316480: exit 1, only '0.1 秒认不出来'; 64 of 118 pictures foreign, framecheck 0 errors. foreign_pr_many.py (F/fp_end.jsonl): 40 of 40 results hold foreign pictures (median 46 %, up to 74 %); 12 are exit 0 without a word, in 7 of these the sound is more than 2 s longer than the pictures; none of the others says more than 0.09 s is lost; framecheck finds no error in 27 of 40.
- **核对人怎么看**：scanBorders takes everything up to 1 MiB more than the longest sound for sound (line 543), and soundRounds accepts any length (line 713). So the rest of a torn picture is played as noise, with exit 0 in one layout. The page is softer: framecheck makes it '修出来了，但有错误' there. In the other layout 36 of 90 pictures are foreign, framecheck finds nothing, and the page says only '中间约 0.1 秒坏了'.
- **核对人的证据**：P = <review>/work/verify_a, P/w5.py a. Line 3175, reference 3170, line 3166 written over the rest. From 505413632: exit 0, 92 pictures (37 foreign, 1 torn), 6.08 s of sound for 3.83 s of picture, 2.1 s of it picture bytes, framecheck 2091 errors. From 503316480: exit 1, 36 of 90 pictures foreign, framecheck 0. Genuine recordings: the largest gap between two pictures is 1.39 times the usual one (P/v5_gaps.py), so a tighter limit is safe.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). scanBorders: let usual = b.sounds.reduce(UInt64(0)) { $0 + UInt64(b.most * $1.bytes) + 2 * b.step }; let farthest = max(usual + usual / 2, b.widest + 2 * b.step), where b.widest is the widest gap measured in the reference. soundRounds: an upper limit for every length tried: let longest = first ? 2 * b.most : b.most + b.grid.
Result: exit 1 in both layouts, sound 3.71 s for 3.79 s, no picture bytes in it. The foreign pictures remain, since a ProRes picture does not say whose it is. So behind a hole the words must say that what follows can be another recording. The reviewer's limit without any reserve would cut genuine gaps of 1.39 times the usual length; keep half as much again.
Test again: genuine ProRes cuts (done: 175 cuts identical to before), clips with two sound tracks, and the first piece, which may have any length.
- **改法（检查人，参考）**：Treat a gap longer than the usual piece of sound (b.most * bytes + 2 steps, without the extra 1 MiB) as a break, so that nothing in it becomes sound. A ProRes picture does not say whose it is: behind a break the report has to say that what follows may be another recording (partial, exit 1).

## 6. iPhone with a spare index: a wiped stretch in the middle is put into the result as pictures and sound, with exit 0 and no hole reported.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:184 ff. (fromOwnIndex takes over every sample without looking at its data)
- **会怎样**：Where the data were wiped to zeros, the new file still lists the pictures and the sound that had been there. The command line says '修好了' with exit 0; the guide promises that the picture jumps to the next good place and that 0 means 'all good'. Only the frame check afterwards notices it (page: '修出来了，但有错误').
- **多常见**：iPhone recordings longer than 10 s with a wiped or overwritten stretch in the middle, one of the damages the guide names.
- **检查人的证据**：F = <review>/work/find. Packaged program: hole_real.py 3061 3061 58720256 8388608 999999999 .MOV (8 MiB of zeros): exit 0 '修好了：avc1 1920×1080，1757 帧，58.59 秒，声音 58.61 秒'; 131 pictures (4.4 s) and 173 pieces of sound are nothing but zeros; framecheck 998 errors. Random holes (holes.py, line 3061 in F/holes.jsonl): 128 KiB 4 of 4, 1 MiB 4 of 4, 8 MiB 2 of 3 are exit 0 with nothing reported; a hole is only reported when it hits a 'moof', and then 10 s are given up.
- **核对人怎么看**：The way with the spare index never looks at the data it names, so a wiped stretch comes out as pictures and sound with exit 0 and no hole. The page notices it through framecheck only when the hole hits several pictures. A wiped 64 or 128 KiB cluster inside one large 4K picture gives 0 framecheck errors and the title '修好了，逐帧检查没有错误'. SOP.md:209 and 422 (damaged places are skipped) are not true for this way.
- **核对人的证据**：P = <review>/work/verify_a. Line 3061 with 8 MiB of zeros at 58720256: exit 0, 131 damaged pictures, 4 s of silent sound, framecheck 998 errors. Random holes: exit 0 in 22 of 24 (3061) and 22 of 24 (3166). Page, P/w24.py: line 12395 (4K) ending right behind a part of its spare index, one wiped cluster at 68485120, 126812160 or 133038080: exit 0, framecheck 0 errors, page '修好了，逐帧检查没有错误' 3 of 3. Size of the damage, P/w18.log: up to 40 % of the picture wrong for about 23 pictures.
- **改法（核对人）**：Built and tested: PictureCheck in <review>/work/verify_a/fixes.diff. While write() copies, look at every picture in the copy buffer, with no extra reading. ProRes: the size in front and 'icpf'. H.264/H.265: the lengths of the parts add up to the size of the picture, and no part holds three zero bytes in a row (the standard forbids them there). Count report.badPictures, print '有 N 帧画面是坏的', exit 1; on the page kind = .withErrors.
Result: 3061: '有 131 帧画面是坏的', exit 1. Wiped clusters in 12395: 15 of 16 noticed; the 16th lies behind the last part of the spare index. No false alarm in more than 250 genuine cuts. Random bytes instead of zeros inside one picture stay unnoticed in 7 of 12 cases; that cannot be seen without comparing.
The reviewer's proposal (leave such pictures out) is bigger and not needed; counting and saying it is enough. Correct SOP.md:209 and 422 for this way.
Test again: genuine recordings of every codec for false alarms (done), and the speed of large files.
- **改法（检查人，参考）**：The same look at the data as for the foreign index pieces: leave out pictures whose NAL lengths do not add up to their size (ProRes: no 'icpf') and the sound next to them, and report the stretch as a gap.

## 7. 1080p ProRes: a hole of 1 MiB is taken for silence, the sound is 0.8 s late up to the end, and the result is called faultless.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real；同 [72]
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:543 and 555 (hole plus picture still counts as an ordinary gap), 711-719 (two sound tracks: zeros fit any number of moments) and 649-654 (one track: nothing but zeros = silence)
- **会怎样**：The zeros of the hole lie where sound could lie, so the program adds about 0.8 s of 'silence' that never existed. From there on the sound is late to the end of the file. The lost picture is not reported.
- **多常见**：1080p ProRes of a camera app that writes no spare index, with a small hole. One such clip here (line 3031).
- **检查人的证据**：F = <review>/work/find, packaged program: hole_real.py 3031 3031 27262976 1048576 200000000: exit 0 '修好了：apch 1920×1080，214 帧，3.57 秒，声音 4.32 秒'; sound 0.82 s late from 0.5 s on; framecheck 214 pictures, 0 errors, so the page says '修好了，逐帧检查没有错误'. Random holes in line 3031 (holes.py, F/holes.jsonl and holes2.jsonl): 1 MiB: 12 of 30 end like this (exit 0, sound more than 0.5 s off), 512 KiB: 1 of 12, 2 MiB: 0 of 12. 4K ProRes (line 3170): 0 of 25.
- **核对人怎么看**：A gap that holds only zeros, or zeros next to sound, is accepted as a piece of sound of any length (lines 649-654 and 713). With the small pictures of 1080p ProRes a 1 MiB hole is shorter than 'farthest', so it becomes silence that is too long, and everything behind it is late. Exit 0, framecheck 0 errors, page good. Rare here: one clip of this kind without a spare index.
- **核对人的证据**：P = <review>/work/verify_a, P/w5.py a. Line 3031, reference 3031, size 200000000, zeros from 27262976 to 28311552: exit 0, sound 4.324 s for 3.567 s of picture, 0.818 s late from there to the end, framecheck 0 errors. Code: IndexRebuildRun.swift:543, 649-654, 713.
- **改法（核对人）**：The same change as for id 5 and 72 (fixes.diff in <review>/work/verify_a): a tighter 'farthest', and the upper limit 'longest' for every length tried, also where a gap is nothing but zeros. Result: exit 1, sound 3.50 s, at most 0.021 s off.
The reviewer's proposal (compare with 'expected') also works for this case, but the limit by the reference's longest piece is simpler and covers id 72 as well.
Test again: genuine recordings with real silence (digital zeros) as sound, genuine cuts (175 identical), random holes in 3031 (done: 65 holes, more than 0.1 s off before in 3, after in 0).
- **改法（检查人，参考）**：Take zeros for silence only if the number of moments is close to 'expected' (within about half a usual piece); otherwise treat the gap as a break.

## 8. iPhone ProRes: a reference with the same pictures but another sound format is accepted, even chosen by the program itself, and picture data are played as noise with exit 0.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuild.swift:293-295 (only size, head length and rate are compared) and src/Sources/ExFATCore/ClipLook.swift:33-41 (nearest by name)
- **会怎样**：Two camera apps on the phone write the same 4K ProRes pictures but other sound (32-bit stereo plus 4 channels, or 16-bit stereo). With the wrong one as the reference the bytes between the pictures are cut up wrongly. Result: 3.2 s of pictures and 18 s of noise, exit 0, framecheck 0 errors, page '修好了，逐帧检查没有错误'.
- **多常见**：People who film ProRes with two apps and keep the clips in one folder, or choose the reference by hand. Here the two kinds lie in different folders; lines 3014 and 3031 have no spare index and need a reference.
- **检查人的证据**：F = <review>/work/find, packaged program. rough_pr.py 3014 300000000 3013,3162: with 3162 exit 0 '修好了：apch 3840×2160，96 帧，3.20 秒，声音 18.15 秒', framecheck 0 errors; with 3013 all right. clip-info says of both '用这段参照视频可以重建'. The other way round (rough_pr.py 3162 300000000 3161,3014): with 3014 exit 1, 0.09 s of sound. auto_ref.py (folder with the cut 3014, then 3162, then 3013): the program's own choice (ClipLook.reference) is 3162.
- **核对人怎么看**：For ProRes only size and header are compared. How the sound lies between the pictures is learned from the reference and never checked against the broken file. With the wrong kind of reference picture bytes become 18 s of noise for 3 s of film, exit 0, framecheck 0 errors, page good. On this disk the two kinds lie in different folders, so it needs a mixed folder or a choice by hand.
- **核对人的证据**：P = <review>/work/verify_a, P/w5.py a. Line 3014 cut at 300000000, reference 3162: exit 0, 96 pictures (3.20 s), 18.15 s of sound, none of it its own, framecheck 0 errors. With reference 3013 it is right. The other way round (3162 with 3014): exit 1, 0.09 s of sound, badSound 5.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). borders() remembers b.usual, the median length between two pictures of the reference where something lies in between; scanBorders collects the same lengths of the broken file in scan.between. In fromBorders: let fitting = scan.between.filter { (b.usual * 2 / 3 ... b.usual * 3 / 2).contains($0) }.count; if b.usual > 0, scan.between.count >= 5, 4 * fitting < scan.between.count { throw RebuildError(.settings, '参照视频的声音和这段的不是同一种格式。换一段用同一个 App、同样设置拍的。') }. The page then offers '换个参照视频再试' by itself.
Result: both wrong pairs refused, 3014 with 3013 unchanged. It needs five gaps (about 2.5 s of film); with only three, badly damaged short pieces were refused needlessly (tried, P/w26.py). For shorter pieces add the reviewer's rule: sound and picture more than 1.5 s apart is not a success.
Test again: every pair of genuine ProRes clips (done: 175 cuts identical), random damage (done: no refusal of what was repaired before in 4831 cases).
- **改法（检查人，参考）**：After the search compare the lengths: sound and pictures more than 1.5 s apart means that the reference's sound does not fit. Say '参照视频的声音格式不一样，换一段同一个 App 拍的' instead of success, and try the next clip in the folder.

## 9. DJI H.264: a reference with another bit depth is accepted, even chosen by the program itself; the whole result has false colours and is called faultless.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real；同 [74]
- **在哪**：src/Sources/ExFATCore/IndexRebuild.swift:291 (other bits = .close, 280: works), src/Sources/ExFATCore/ClipLook.swift:38-41, src/Sources/ExFATCore/IndexRebuildRun.swift:139, src/Sources/ExFATDoctorApp/VideoRepair.swift:1122
- **会怎样**：The new file gets the decoder settings (avcC) of the reference. In H.264 these hold the bit depth. A 10-bit drone recording repaired with an 8-bit one is decoded as 8 bit: every picture is pink and much too bright, in every player. That is no decoding error, so framecheck reports none and the page says '修好了，逐帧检查没有错误'.
- **多常见**：1 of the 8 H.264 recordings of this drone is 10 bit, and no other 10-bit one lies near it. H.265 is not affected: 8-bit and 10-bit recordings have the same settings block there (colour_tags.py).
- **检查人的证据**：F = <review>/work/find, packaged program. rough.py 1335 150000000 12391: exit 0, 270 pictures, framecheck 0 errors. Mean brightness with Apple's decoder 149 instead of 113 (F/av/avread), with FFmpeg 144 instead of 112 and the colour shifted (ffmean.py); pictures: F/av/orig1335_30.png and F/av/rough1335_30.png. The other way round (rough.py 12391 150000000 1335,1208): with 1335 the brightness is 22.8 instead of 36.8. auto_ref.py: with 12391 and 1208 in the folder the program itself chooses 12391 for line 1335.
- **核对人怎么看**：fit() returns .close when the bits differ, and .close counts as works. For H.264 the description from the reference decides how the pictures are read, so every picture gets wrong colours. framecheck sees no error and the page says it is fine. Rare: 1 of the 8 H.264 recordings of this drone is 10 bit.
- **核对人的证据**：P = <review>/work/verify_a. Line 1335 (10 bit) with reference 12391 (8 bit): exit 0, framecheck 0 errors, page good; mean value of the pictures 110 becomes 156, difference 40 to 46 of 255. Line 1205 (8 bit) with reference 1335: 25 becomes 6, difference about 19. With a fitting reference the difference is 0.0. H.265 recordings of both kinds have the same description (hvcC), so they are not affected. Code: IndexRebuild.swift:284-296.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). New case otherDepth in ClipHead.Fit; in fit(): if hevc == false, let a = bits, let b = reference.bits, a != b { return .otherDepth }. Sentences in compare() and in the page's misfit(): '参照视频的颜色深度不一样：坏的是 10 位，参照是 8 位。' ClipLook.reference asks fit(), so the automatic choice is cured by the same line.
It must stay limited to H.264: for H.265 the notes' number is often wrong (id 77) and the description is the same, so refusing there would reject good references for nothing.
Result: both wrong pairs refused, 1205 with 1206 unchanged. Test again: H.265 pairs with different numbers must still be accepted, and the automatic choice in a mixed folder.
- **改法（检查人，参考）**：For H.264 refuse a reference with other bits ('坏的是 10 位，参照是 8 位') in fit(), so that ClipLook does not choose it either. The settings cannot be read from the pictures, they carry none (inband.py). But the two blocks differ only in profile and the two bit depths (sps_diff.py), so the right one could also be written from the reference's.

## 10. DJI recording whose first piece is overwritten: a reference with another frame rate or picture size is not refused, and the result plays at the wrong speed.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:121-125 (settings are compared only 'if let mine') and src/Sources/ExFATDoctorApp/VideoRepair.swift:1106, 1135-1143 (the warning compares only the file extension)
- **会怎样**：The settings stand only in the first note. When it is gone, any DJI clip is accepted as the reference without a warning. A 29.97 fps recording came out with 23.976 fps: 25 % too slow, framecheck 0 errors, page '只修出一部分 … 修出来的这段能正常播放。'. With a vertical reference the file says 1728×3072 for horizontal pictures.
- **多常见**：Rare: the first cluster must be lost, and the person must choose a clip with other settings by hand (nothing is chosen automatically then).
- **检查人的证据**：F = <review>/work/find, packaged program. nohead.py 2885 131072 2889,2909: with 2909 exit 1 '158 帧，6.59 秒，声音 5.78 秒 // 开头约 1.2 秒没能找回', framecheck 0 errors; right are 5.27 s (with 2889). nohead.py 597 131072 1526,601,572,2904,110: with 601 'hvc1 1728×3072', with 572, 2904 and 110 a wrong rate, framecheck 127 to 237 errors.
- **核对人怎么看**：When the first bytes are lost, 'mine' is nil and compare() is skipped, so the picture time comes from any reference. The film then plays at four fifths or half of its speed and only '开头约 … 秒坏了' is said. Rare: the first cluster must be lost, and on the page one gets there only through '换一种修法再试' with a hand-picked clip.
- **核对人的证据**：P = <review>/work/verify_a, P/w21.py and P/w30.py. Line 2885 with its first 131072 bytes zero, reference 2909: exit 1, 6.59 s instead of 5.27 s. Line 597 the same way, reference 572: 5.67 s for 170 pictures instead of 2.84 s. With reference 601 the film says 1728 x 3072. The page does accept such a file (P/w30.py: it counts as having no index).
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). Groups.step = median step of the camera's clock per picture in the reference's first 60 notes. In fromGroups: if let mine = step of the found groups, let its = g.step, abs(mine / its - 1) > 0.01 { throw RebuildError(.settings, '参照视频的帧率不一样：坏的是 29.97 帧，参照是 23.97 帧。') }. Result: 2909 and 572 refused, 2889 and 1526 unchanged.
The size cannot be read once the start is gone (601 has the same rate and still passes). For that only words help: when the start is lost, say that the reference must have exactly the same size and settings.
Test again: genuine cuts of every frame rate (done, 160 DJI cuts identical) and slow-motion recordings.
- **改法（检查人，参考）**：The clock in the notes (field 3.1.2) gives the real picture time: compare the step between two neighbouring notes with the reference's picture time and refuse when they differ by more than 1 %. For the size: warn that the beginning is gone and that the reference must have exactly the same settings.

## 14. In repaired iPhone HEVC clips the last three pictures in front of every key picture cannot be reached by a jump or used as the start of a cut.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real；同 [15]
- **在哪**：Sources/ExFATCore/MovieIndex.swift:544-584 (written(after:) writes only stsd, stts, ctts, cslg, stss, stsc, stsz and stco/co64) and :320-363 (add(fragment:) ignores the 'sbgp' of every 'traf')
- **会怎样**：iPhone HEVC uses open groups: pictures shown just before a key picture need the group in front of it. The index says so with the sample group 'sync' (sgpd 0x14/0x15 plus sbgp). The spare index inside the clip carries it in 'hoov' and in every fragment, but the program drops it. Apple's programs then treat every key picture as a clean start. A jump to one of the three pictures before it fails: AVAssetReader skips them, AVAssetImageGenerator gives error -11821, and AVPlayer stands on an older picture. A cut that starts there loses up to three pictures. Playing straight through is fine, so framecheck finds nothing and the page says '修好了，逐帧检查没有错误'.
- **多常见**：Every HEVC iPhone clip repaired through its spare index: 12 of the 18 ordinary iPhone clips with a spare index in the list. 5 to 15 % of their pictures are concerned (leading.py). H.264 iPhone clips and DJI are not affected.
- **检查人的证据**：All scripts are in <review>/work/write.
- vseek.swift + vseekcmp.py: line 3034 (packaged 1.3, own way), 36 jumps around 3 key pictures. 9 are wrong in each of the three ways (reader, image generator, player), always at -3, -2, -1 pictures (out/vseek_3034.txt).
- Line 12395: 9 of 24 wrong, error -11821 (out/vseek_more.txt).
- Controls: H.264 clip 3057 0 of 24, DJI clip 11026 0 of 28 (out/vseek_dji.txt).
- cutexport.zsh 3.6885 (Apple's avconvert cuts 1 s): original 60 pictures; repaired 57, the first at 0.05 s (out/cutexport.txt).
- Cure: addsync.py puts sgpd and sbgp 'sync' back. Then 0 of 36 jumps are wrong in all three ways, and the export has 60 pictures whose first 8 equal the original's.
- hoovgroups.py 3034 shows that the spare index carries the group itself.
- **核对人怎么看**：The new 'stbl' is written from stsd/stts/ctts/cslg/stss/stsc/stsz/co64 only (MovieIndex 544-585). The sample groups of the recording are dropped, and those in the fragments are never read (add(fragment:) 320-344). iPhone HEVC has open picture groups: the first key picture is group 1 of 'sync', all others group 2. Without that box Apple's decoder cannot start for the pictures shown just before a key picture. Played from start to end everything is perfect, so the check and the page say 修好了, but jumping there fails and cuts lose these pictures. Nothing about it in the guide. I found 'sync' in 2,758 iPhone HEVC clips of the list; H.264 and DJI clips have none and are not affected.
- **核对人的证据**：lib/t14.py, t14b.py, t14e.py in <review>/work/verify_b (called V below), with AVAssetImageGenerator, AVAssetReader and pass-through export. Lines 3034 (92 %), 3032 (80 %), 3023 (60 %), repaired by the packaged program from their own spare index: 9 of 24 jumps each fail or differ, always the 3 pictures before a key picture (error -11821). One-second exports lose 2 to 3 pictures (3023: 61/60 -> 58/58; 3032: 25/24 -> 22/22). Control line 3057 (H.264): 0 of 24. With the change below: 0 of 24 in all four, and the groups are the original's sample by sample (t14d.py: lines 3034, 3032, 3023, 12395, 0 differences).
- **改法（核对人）**：All my changes are one patch, V/out/all_fixes.diff; the built and tested copy is V/fix. MovieIndex.swift: (1) SampleTable gets `var groups: [BoxType: [Run]] = [:]`, `static let groupKinds: [BoxType] = ["sync", "roll", "prol"]` and `mutating func join(_ boxes: [MovieBox], from first: Int)`: for every 'sbgp' whose kind mb32(b, 4) is in groupKinds, read the pairs (count, index) (number of pairs at byte 8, in version 1 at byte 12), cut them to `count - first`, fill the rest with index 0 and append them to groups[kind]; a kind known before but missing in these boxes gets index 0 for the new samples. (2) Call `join(stbl.all("sbgp"), from: 0)` at the end of init?(stbl...), and in add(fragment:) after the 'trun' loop of each traf `new[k].samples.join(traf.all("sbgp"), from: before)` with `let before = new[k].samples.count` taken in front of that loop. (3) In written(after:), just before 'stsc', for every kind: take the old 'sgpd' of that kind; runs = groups[kind], or if empty the old one-run 'sbgp' value for all samples; cut or fill the runs to `count`; if any index is not 0, append the old 'sgpd' and a new 'sbgp' version 0 (kind, number of runs, runs). The reviewer's short form (first key picture 1, other key pictures 2, rest 0) also gave the original's groups in 10 of 10 clips picked at random, but joining the boxes serves 15 and 25 too. Test again: t14d.py and t14e.py on these lines; DJI and ProRes by reference (no groups may appear); the video self-test (36 of 36 passed with it).
- **改法（检查人，参考）**：After 'stss' write the old 'sgpd' of type 'sync' and an 'sbgp': first key picture group 1, every further key picture group 2, all others 0. That is how all 33 HEVC originals are marked. Or join the 'sbgp' of 'hoov' and of the fragments.

## 15. The sound of repaired iPhone clips comes 47.9 ms too early in Apple's programs.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real；同 [14]
- **在哪**：Sources/ExFATCore/MovieIndex.swift:544-584 (the sample group 'roll' of the sound track is dropped)
- **会怎样**：iPhone AAC sound starts with 2112 moments of decoder run-up. The index says this twice: in the edit list (kept) and in the sample group 'roll' (sgpd/sbgp, dropped). Without the group Apple's AVFoundation cuts the run-up twice, so at time 0 moment 4224 of the track is heard instead of 2112. All sound is 2112/44100 s = 47.9 ms ahead of the picture, also in exports. The page says '修好了'. ffmpeg and afconvert are not affected, which is why framecheck and a comparison of samples cannot notice it.
- **多常见**：Every ordinary iPhone clip with such sound: 17 of the 18 with a spare index in the list (not 12395, the newest, with spatial sound). DJI sound has no such group.
- **检查人的证据**：- own_batch.py -> out/own_batch.txt: 17 of 17 such clips repaired with the packaged 1.3 (lines 3, 1313, 3023, 3027-3030, 3032-3034, 3057-3059, 3061-3063, 12396) give 'original moment 2112, repaired moment 4224'. align.py measures it.
- Line 3034 also with AVPlayer (play.swift + playcheck.py) and with Apple's avconvert (expcheck.py): 2112 against 4224.
- Cure: addroll.py, or my changed build in copy/. Then 0 of 878,464 decoded values (3034) and 0 of 2,641,738 (3057) differ from the original.
- **核对人怎么看**：Same cause as 14: the group 'roll' of the AAC track is dropped. Apple's programs then no longer leave out the 2112 moments of run-in, so all sound plays 2112 / 44100 = 47.9 ms too early against the picture for the whole clip, while the page says 修好了. Not in the guide. I only measured AVFoundation, not other players.
- **核对人的证据**：lib/t14b.py and t14e.py compare the decoded sound sample by sample. Lines 3034, 3032, 3023 and 3057, repaired by the packaged program: what the repaired file plays, the original plays exactly 2112 moments later. With the fixed copy: 0 moments, difference 0.0000 in all four. Survey of the list: 3,821 iPhone AAC tracks have 'roll' as one run over all samples, 202 have none (line 12395 is one of those and stays right).
- **改法（核对人）**：The change given under 14 (kind "roll"). If only this one is wanted: in written(after:), before 'stsc', append the old 'sgpd' of kind 'roll' and an 'sbgp' version 0 with one run (count of the new table, index 1), only if the old table had such an 'sbgp'. Test again: t14e.py on lines 3034 and 3057; line 12395 must not get a group on its AAC track.
- **改法（检查人，参考）**：For sound tracks append the old 'sgpd' of type 'roll' and an 'sbgp' with one run (all samples, group 1).

## 16. The repaired clip takes its rotation from the reference, so it can lie on its side or stand upside down and is still called good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:284-296 (fit does not look at the rotation) and :317-345 (not read from the notes); ClipLook.swift:24-42 (automatic choice); MovieIndex.swift:493-495 (tkhd of the reference with its matrix is copied)
- **会怎样**：The matrix in 'tkhd' is the reference's. If the camera was held differently in the two clips, a portrait clip lies on its side, a landscape clip is turned by 90 degrees, or the picture is upside down. The program even chooses such a reference itself, because it compares only model, size, codec and rate. Exit 0, framecheck ok, page '修好了，逐帧检查没有错误'. Neither the page nor the guide mentions rotation.
- **多常见**：Whenever the neighbouring clip was held differently, as with portrait and landscape shots on a Pocket 3 in one folder. Here 6 of 558 automatic choices; more when the person picks the reference.
- **检查人的证据**：case.py with the program's own automatic choice of reference (results in out/caseA.txt, caseB.txt, caseF1.txt):
- line 11026 by 11025, cut at 40 %: 270 degrees becomes 0.
- 11027 by 11026, 50 %: 0 becomes 270.
- 2609 by 2608, 60 %: 180 becomes 0.
Reference picked by hand: 1269 by 6 comes out upside down (caseH2). iPhone ProRes 3031 with a copy of itself marked upright: portrait lies on its side (caseE3).
autoref.py all (out/autoref_all.txt): of 558 DJI/ProRes clips that get an automatic reference, 6 get one held differently (2609, 2610, 11026-11029).
- **核对人怎么看**：The picture matrix (tkhd) is copied from the reference (MovieIndex 493-495), and fit() (IndexRebuild 284-296) does not look at the direction. A clip shot upside down or upright comes out turned wrongly, or a normal clip gets turned by the reference, and the page says 修好了. It is mild: seen at once and turned back in any editor. 12 of the 545 DJI clips are turned. The guide asks for the same settings but says nothing about how the camera was held.
- **核对人的证据**：lib/t16c.py, t16d.py. Packaged program: lines 11026 and 11028 by 11025, 11025 by 11026, 2609 by 2608, 1269 by 6, 6 and 10 by 1269 all get the wrong matrix. The direction is written in DJI's notes: Pocket 3 part 2 field 5.1 (missing = 0 degrees, 1 = 180, 5 = 270), action camera part 1 field 9.1 (missing or 1 = 0, 3 = 180); this agrees with the matrix in all 509 clips of these two cameras. With the change the matrix equals the original's number for number in all seven cases.
- **改法（核对人）**：IndexRebuild.swift: ClipHead gets `var turn: Int?`; in dji(), after head.model: `switch head.model { case "dvtm_PP-101.proto": if let n = Notes.field(stream, 5) { head.turn = [0: 0, 1: 180, 5: 270][n.bytes.flatMap { Notes.field($0, 1)?.value } ?? 0] }; case "dvtm_ac103.proto": head.turn = [1: 0, 3: 180][Notes.field(who, 9, 1)?.value ?? 1]; default: break }`. In fit() `.same` only if `bits == reference.bits && turn == reference.turn`, otherwise `.close`. IndexRebuildRun.make(): `var profile`, and before the switch `if let turn = mine?.turn { profile.index.turn(profile.video, turn) }`. MovieIndex gets `mutating func turn(_ track: Int, _ degrees: Int)`, which writes the matrix of that track's tkhd (byte 40, version 1: byte 52) with w, h from the 8 bytes behind it: 0 = 1,0,0 / 0,1,0 / 0,0; 180 = -1,0,0 / 0,-1,0 / w,h; 270 = 0,-1,0 / 1,0,0 / 0,w. The code for 90 degrees is not in any clip here: an unknown code must leave turn nil (the reference's matrix stays, as today). Nothing can be read for ProRes or the Mavic: one sentence in the guide, 画面的方向照参照视频。 Test again: t16d.py.
- **改法（检查人，参考）**：DJI writes the rotation into its first notes (Pocket 3: part 2, field 5.1, where 1 = 180 and 5 = 270 degrees; action camera: part 1, field 9.1). Read it in ClipHead.dji, do not count another one as .same, and write the matrix that belongs to it. For iPhone ProRes say next to the result that the direction follows the reference.

## 17. An iPhone ProRes clip repaired with a reference of another sound layout gets full-scale noise as its sound and is called good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:293-295 (fit ignores the sound tracks); IndexRebuildRun.swift:617-669 (one-track case accepts pieces of any length) and :847-913; ExFATDoctorApp/VideoRepair.swift:734-755 (the length of the sound is never compared with that of the pictures)
- **会怎样**：Apple's Camera app writes two sound tracks (4 channels and 2), Final Cut Camera one. With a one-track reference both tracks and the notes between them are written as one track. The result is loud noise, 5.7 times as long as the picture. Report: badSound 0, holes 0, lostAtEnd 0, exit 0, framecheck ok, so the page says '修好了，逐帧检查没有错误'. clip-info answers worksWithReference true, and with both kinds in one folder the program picks such a pair by itself.
- **多常见**：iPhone ProRes cut before its first spare index (about the first 5 to 10 s) with clips of both apps at hand. The Camera app's stereo/spatial sound setting probably changes the track layout too (not tested). Not frequent, but the result can hurt ears and speakers.
- **检查人的证据**：- case.py E8_camera_by_fcc 3014 3162 300 (out/caseE8.txt): '修好了：apch 3840×2160，96 帧，3.20 秒，声音 18.15 秒'. Mean level -6.0 dB, peak 0 dB; original -28.7 and -11.0 dB.
- Automatic choice of this pair: folder autopair/ (links), 'auto-reference' command in copy/, which calls ClipLook.reference unchanged.
- Cure tried in copy/ (a piece longer than twice the longest of the reference is no sound): the same pair now says '没有声音 / 有 6 小段声音认不出来', exit 1. The right pair 3166 by 3167 is unchanged (75 pictures, 2.93 s of sound).
- **核对人怎么看**：Nothing compares the sound layout of the reference with the recording. Two-track clips of the iPhone camera app (8 + 16 bytes a moment) and one-track clips of Final Cut Camera (4 bytes) have the same size, rate and header length, so fit() says they match, and soundRounds (617-669) takes whatever lies between two pictures. The result is many times too much sound, mostly full-scale noise, called 修好了. Both kinds come from the same phone, so the mix-up is likely enough.
- **核对人的证据**：lib/t17.py, line 3014 by 3162, 300 MB: rc 0, 3.2 s of picture, 18.15 s of sound at full scale, page 修好了. lib/t17b.py repeats it with the colour bytes in my copy made equal, so that only the sound test counts: packaged 18.24 s of sound, 12.21 s of it foreign; fixed copy: no sound, badSound 6, page 画面修好了，没有声音. Between lines 3014 and 3162 the new colour test (18) refuses before that.
- **改法（核对人）**：The new listen() given under 36; its line for this case is `if rounds.isEmpty || lost.count > scan.gaps.count / 2 { bad += lost.count; lost = []; rounds = [] }`: if at more than half of the places much more lies than the sound that is due, the reference has another kind of sound, and the picture alone is kept. The reviewer's 'nil for a piece > 2 x b.most' would refuse real sound: line 3178 has 119,232 moments between two pictures where the usual reference has 24,288 at most. A refusal 声音格式不一样 is not needed: the picture is right, and with 22 the page then offers another reference. Test again: t17b.py both ways round, split.py (real clips whose sound lies in several parts), reg.py.
- **改法（检查人，参考）**：In soundRounds return nil for a piece longer than 2 x b.most, and refuse with '参照视频的声音格式不一样' when the laid sound and the pictures differ by more than about a second.

## 18. The colour marks of the ProRes reference are written into the repaired clip although every picture says its own.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:293-295 (fit compares only size, header length and rate) and ProResHead :375-411; MovieIndex.swift:556 (stsd of the reference is copied)
- **会怎样**：'colr' and Apple's log mark 'logs' come from the reference. Editing programs choose the colour conversion by them, so the clip is shown and graded in the wrong colour space. fit says .same, the page says nothing. The same would happen with a Log, HLG or SDR reference of the same size from the same app.
- **多常见**：iPhone ProRes cut before its first spare index when the neighbouring clip was shot with another colour setting or app. The list holds only log clips of two kinds; the HLG/SDR case follows from the code.
- **检查人的证据**：- out/caseE8.txt (3014 by 3162): colr 9-2-9 becomes 2-2-9, logs com.apple.rec2020.apple-log becomes com.apple.apple-wide-gamut.apple-log. out/caseE1.txt (3162 by 3014): the reverse.
- marks.py: in all 24 iPhone ProRes clips the three bytes in the header of each clip's first picture (primaries, transfer, matrix) equal 'colr', so the program could have seen the difference.
- **核对人怎么看**：The sample entry with 'colr' and the Log mark comes from the reference, while every ProRes picture carries its own colour numbers, which are not compared. Log footage gets marked as normal or the other way round, so editors show wrong colours; the page says 修好了.
- **核对人的证据**：Line 3014 by 3162: the pictures say (9, 2, 9), the new 'colr' says (2, 2, 9) with the Log mark; the reverse for 3162 by 3014. In all 24 iPhone ProRes clips bytes 22 to 24 behind the start of a picture are the three numbers of 'colr' (lib/pro_survey.py: lines 3013-3016 and 3031 have 9,2,9, lines 3161-3179 have 2,2,9). Fixed copy: both pairs are refused with the message below.
- **改法（核对人）**：IndexRebuild.swift: ProResHead `static let length = 25`, `var colours: [UInt8]`, `colours = Array(b[i + 22 ..< i + 25])`, the guard `i + Self.length <= b.count`, and every place that reads 24 bytes for a head (IndexRebuild 635; IndexRebuildRun 527, 850, 1124) reads ProResHead.length. ClipHead `var colours: [UInt8]?`, filled in ClipHead.of. Fit gets `case otherColours`; in fit(), behind the size test of ProRes: `if let a = colours, let b = reference.colours, a != b { return .otherColours }`. Message in IndexRebuildRun.compare: 参照视频的颜色设置不一样（比如一段是 Log，一段不是）。 In VideoRepair.misfit: 颜色设置不一样（比如一段是 Log，一段不是）。 + again. The window program compiles with the new case. Test again: t17.py, and every ProRes clip with a reference of its own kind (reg.py: nine cuts, same result as before).
- **改法（检查人，参考）**：Keep header bytes 14-16 of the first picture (primaries, transfer, matrix) in ClipHead. Treat a difference as a misfit and say it ('参照视频的颜色设置不一样').

## 19. When the DJI camera itself lost pieces of sound, the repaired sound runs ahead of the picture by seconds and the result is called good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:373-411 (pieces are laid end to end; only holes in the data bring sound and picture together again)
- **会怎样**：Some recordings have pauses in the sound because the camera dropped pieces while recording. The original index keeps them as longer durations. The program lays the pieces without a gap, so from the first pause on the sound comes too early, more and more. Exit 0, no warning, although its own line shows sound and picture of different length.
- **多常见**：2 of the 509 DJI clips with sound, both from the action camera (2 of its 19 clips), counted with soundstts.py.
- **检查人的证据**：- case.py H1 1267 1266(its automatic choice) 99%: '修好了 … 110.68 秒，声音 103.79 秒'. soundtimes.py against the original: -0.43 s at 78 s, -1.32 at 88, -4.12 at 99, -7.62 at 111 s.
- case.py H2 1269 6 65%: '156.14 秒，声音 152.87 秒', -4.25 s at 157 s. lostsound.py: a cut at the very end would give -36.7 s.
- interleave.py: in the original the sound always lies +0.61 s behind its picture in the data; in the repaired file this drifts to -6.89 s, so the data itself shows the pauses.
- Cure in copy/ (silence when several pieces in a row lie later than usual): largest error 0.30 s instead of 7.62 (out/cure1.txt).
- **核对人怎么看**：Sound pieces are put end to end (IndexRebuildRun 404-410). Where the action camera could not keep up at 119.88 pictures a second it left out sound, and after each such pause the repaired sound runs further ahead. rc 0, 修好了. It hits 2 of the 509 DJI clips with sound (lines 1267 and 1269), but there by 7.5 and 34 seconds in all. In these two clips it is the worst silent error of the DJI way.
- **核对人的证据**：lib/t19.py. Line 1267 by 1266 at 99 %: 110.677 s of picture, 103.787 s of sound, -0.427 s from 76.7 s on, growing to -7.616 s, page 修好了. Line 1269 by 6 at 65 %: -0.341 s from 126 s on, growing to -4.245 s, page 修好了. With my rule: 1267 at most 0.235 s off (only in the last 2.5 s), 1269 never more than 0.064 s. The same rule played through on all 509 clips whole and cut at 77 % and 41 % (lib/t19g.py, 1,521 cuts) puts in silence only in 1267 and 1269; line 10 at full length gives the same result as before.
- **改法（核对人）**：The reviewer's rule (6 pieces in a row more than 1.5 pieces later than the middle of 50) would break 8 good clips: lines 6, 7, 8, 9, 11, 12, 13 at full length (this camera writes the last second of pictures before its sound: +0.98 s) and line 2854 (0.13 to 0.15 s late for 320 s). Use this, in fromGroups in front of `for (k, s) in mine.enumerated()`: `var late: [Double] = [], before = table.count; for s in mine { late.append(Double(number[s.after]) * picture - Double(before) * piece); before += s.sizes.count }; var ever = late, least = Double.infinity; for k in late.indices.reversed() { if Double(number[min(to, found.count)] - number[mine[k].after]) * picture >= 2 { least = min(least, late[k]) }; ever[k] = least }; var made = 0.0, middle = 0.0, usual: [Double] = []` and as the first lines of the loop: `if k >= 8, k < 400 ? k % 8 == 0 : k % 32 == 0 { middle = usual.suffix(400).sorted()[min(usual.count, 400) / 2] }; let gap = min(ever[k], late[k]) - made - middle; if k >= 8, gap > 1.5 * piece, gap < 3600 { let next = late[k ..< min(k + 6, late.count)].sorted(); let n = Int(near: (next[next.count / 2] - made - middle) / piece); quiet(n); made += Double(n) * piece }; usual.append(late[k] - made)`. quiet(n) appends n silent pieces exactly as lines 390-394 do now. So: silence only if this piece and all later ones stay late. Also worth having: not 'good' when sound and picture differ by more than 1 s and more than 1 % (line 2481's original itself differs by 1.47 s = 0.16 %, so seconds alone would give a false alarm). Test again: t19.py on 1267 and 1269, t19g.py, reg.py on one of lines 6 to 13 at full length and on normal DJI clips.
- **改法（检查人，参考）**：When several pieces in a row lie behind later pictures than usual, put silence in as is already done at holes. At the very least do not call it good when sound and picture lengths differ by more than about a second.

## 20. A DJI H.264 clip repaired with a reference of another bit depth gets completely wrong colours without a word.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:291 (other bit depth is only .close); IndexRebuildRun.swift:139 and ExFATDoctorApp/VideoRepair.swift:1122 (.close is accepted silently)
- **会怎样**：DJI does not repeat the decoder settings in the pictures; they exist only in 'avcC', which is taken from the reference. With 10-bit pictures and an 8-bit 'avcC', or the reverse, every picture decodes, but pink and purple or much too dark. framecheck reports no error, the page says '修好了，逐帧检查没有错误'. The guide (4.7) promises '设置对不上的，会当场说哪里不一样'.
- **多常见**：People who shoot normal and D-Log on a Mavic 3 in H.264. A clip of the same depth in the folder is preferred, so it hits when there is none or when the person picks the reference. Pocket 3 HEVC is not affected (same description for 8 and 10 bit).
- **检查人的证据**：- case.py C 1335 1205 400 (10 bit by 8 bit, Mavic 3 Pro): exit 0, avcC profile 6e becomes 64, 0 of 105 pictures equal to the original, mean brightness 449.6 becomes 577.9. Pictures: out/c_orig.png, out/c_rep.png.
- case.py C2 1205 1335 60: 0 of 108 equal, 160.4 becomes 57.6 (out/c2_orig.png, c2_rep.png).
- clip-info 1335 --reference 1205: worksWithReference true, bits 10 against 8.
- With no clip of the same depth in the folder the program chooses it itself (autopair3/).
- **核对人怎么看**：For DJI another bit depth only makes the fit 'close' (IndexRebuild 291), and 'close' works; the window program even takes such a clip by itself when nothing better is there. With H.264 the parameter sets differ: the pictures decode without an error and with wrong colours, so the page says 修好了. Only Mavic 3 Pro H.264 clips are hit (7 clips with 8 bits, 1 with 10 bits here).
- **核对人的证据**：lib/t20.py. Line 1335 (10 bits) by 1205 (8 bits), 150 MB: rc 0, 270 pictures, page 修好了, 0 of 40 decoded pictures right, mean brightness 0.44 -> 0.60. Line 1205 by 1335: 0 of 40, 0.108 -> 0.027. clip-info says worksWithReference true. Fixed copy: rc 2, 参照视频的色彩位数不一样：坏的是 10 位，参照是 8 位。
- **改法（核对人）**：Only for H.264. IndexRebuild.swift fit(), in place of line 291: `if hevc != true, let a = bits, let b = reference.bits, a != b { return .otherBits }`, then `.same` or `.close` as now; new case otherBits in Fit; messages in IndexRebuildRun.compare (参照视频的色彩位数不一样：坏的是 N 位，参照是 M 位。) and VideoRepair.misfit (色彩位数不一样：坏的是 N 位，这段是 M 位。). For H.265 it must stay 'close': the Pocket 3 has the same parameter sets for both, and lines 1456 by 1526, 1526 by 1456 and 1460 by 1504 are repaired with 20 of 20 pictures identical to the original (lib/t20d.py); refusing there would be a needless failure. Test again: t20.py both ways, t20d.py.
- **改法（检查人，参考）**：For H.264 return a misfit when the bits differ and name it ('参照是 8 位，坏的是 10 位').

## 26. When the rest of the file is nothing but zeros, the page says "修好了，逐帧检查没有错误" and the command line says "修好了" with exit code 0; neither mentions the empty part, although the program has noticed it.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real；同 [53]
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:72 and 85-89 (flag set, lostAtEnd left at 0); Sources/ExFATDoctorApp/VideoRepair.swift:732-754 (flag never used); Sources/exfat-doctor/main.swift:534-540 (not printed, exit 0)
- **会怎样**：A copy that has its full size but whose second part was never filled (interrupted copy, unreadable stretch filled with zeros, or the hole the 1.2.1 copier could leave, SOP.md line 5) has lost its index and lands on this page. The repaired video holds only the part in front, and the result is green. The only trace is "blankAtEnd":true in the JSON line, which the page decodes and ignores. The person has no reason to copy again from the source and may wipe it. For an empty stretch in the MIDDLE the page does say "原盘还在的话，重新拷一次再修". An iPhone clip with a spare index gets a wrong reason instead: the zeros are counted as "还没写进备用索引，找不回来". The code comment at isBlank (a camera takes room before it fills it) explains the choice, but the guide says nothing about an empty end.
- **多常见**：Plausible for real users: an interrupted copy is the first use the guide names for this page (4.7), and copies that keep the full size with zeros behind are one form of it. If the camera had only reserved the room, nothing is missing and the silence does no harm; the program cannot tell which it is. Not a regression: the 1.2.2 code also leaves a blank end out for untrunc.
- **检查人的证据**：<review>/work/safety/exp/blank.py: clip 2590 (434 pictures), reference 2582. First 50 % kept, rest zeros: 217 pictures, exit 0, lostAtEnd 0, blankAtEnd true. First 10 % kept: 36 pictures, 0.60 s, exit 0. In both cases the page's own VideoRepairJob (compiled from the snapshot without a window) ends with outcome kind good, unknown nil. exp/blank2.py 12: zeros from 12 random places on: 12 of 12 exit 0, not a word about the rest. exp/blank_own.py: clip 3057, 60 % kept: exit 1, "结尾约 23.5 秒没能找回".
- **核对人怎么看**：The program sees the empty rest (IndexRebuildRun.swift:72). Line 85 then leaves lostAtEnd at 0, the page never reads the flag (VideoRepair.swift:732-754), and the command line neither prints it nor changes its exit code (main.swift:534-540), although SOP.md:334 says only 0 means all is well. The guide says nothing about an empty end. The excuse in the comment (a camera takes room before it fills it) holds for Sony, which goes the old way. Intact DJI and iPhone clips show no such room. I cannot rule it out for a DJI recording that broke off, but 'the rest is empty' is true in both cases. An interrupted copy is the first use the guide names for this page. Not a regression: 1.2.2 was silent too.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b26.py, line 2588 (322 pictures), reference line 2574: first 45 % kept, rest zeros -> command line '修好了 … 144 帧，2.40 秒', exit 0, JSON blankAtEnd true, lostAtEnd 0; page kind=good, green, no hint (V/png/b26_45.png). V/tools/b69.py, ordinary iPhone lines 3028 and 3062, 60 % kept, rest zeros: '最后约 17.8 / 20.6 秒还没写进备用索引，找不回来', although a new copy would bring it back. V/tools/room.py, bytes behind the last sample in intact clips: 0 in all 544 DJI clips, at most 26 KB in 43 iPhone clips, over 1 MB of blank room in 91 of 92 Sony clips.
- **改法（核对人）**：All fixes in this answer marked 'tried' are in two patches against the snapshot that build cleanly: V/out/patches/core.diff and V/out/patches/page.diff. Here: (1) IndexRebuildRun.swift:72 -> report.blankAtEnd = isBlank(from: max(draft.end + UInt64(v.samples.sizes.max() ?? 0), dataEnd - min(dataEnd, 1 << 20)), to: dataEnd). (2) Line 85: drop '!report.blankAtEnd,' so the loss is counted and the exit code becomes 1. (3) main.swift after line 537: if r.blankAtEnd, r.lostAtEnd >= 0.2 { print("文件的末尾是空的，没有内容：原盘还在的话，重新拷一次再修。") }. (4) Page: RepairOutcome gets 'var emptyEnd = false', set from r.blankAtEnd in outcome(d, r). The first hint in MissingHints (View:599) begins with outcome.emptyEnd ? "后面约 \(clipTime(s))是空的，没有画面可修。原盘还在的话，重新拷一次再修。" : … . In otherReferenceHelps: o.unknown != nil && !o.bySpareIndex && !o.emptyEnd || … . Add one sentence to SOP.md below line 209. The reviewer's variant (lostAtEnd stays 0, only a hint) would keep the green title, exit 0 and the wrong reason for iPhones. Do not apply the rule to the old way: Sony's reserved room would be called a loss. Tried: 45 % -> '只修出一部分', exit 1; iPhone -> '后面约 17.8 秒是空的 …'. Test again: plain cuts stay green (84 cuts of 7 DJI clips did), iPhone clips with a spare index, the self-test (video part 36 of 36).
- **改法（检查人，参考）**：Keep lostAtEnd at 0, but say it: carry the size of the empty rest in the report, print one line on the command line and show one hint under the result, e.g. "文件后面约 N% 是空的。本来录得更长的话：原盘还在，就重新拷一次再修。"

## 27. A broken video that changes while it is being repaired is not noticed: exit code 0 and "修好了" with only part of the pictures, or with another file's data.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:959 (write() opens the path a second time; size, date and file number are never compared with the handle opened in run(), line 64)
- **会怎样**：Still being copied: only what was there at the start is repaired, and the page calls it good. Written over in place, or replaced by another file of the same name, between finding and writing: the new index points into foreign data, yet the program reports "done" with exit 0. On the page the frame check catches the last two cases, but not the first. Only a file that gets shorter during writing is noticed.
- **多常见**：Rare: somebody picks a file that is still being copied. Replacing or overwriting it within the run is very rare.
- **检查人的证据**：All in <review>/work/safety/exp (my build of the unchanged snapshot; my interposed library only slows a read or write down). change2.py: 30 of 60.6 MB there at the start: exit 0, 193 of 396 pictures, lostAtEnd 0. 10 MB overwritten with zeros during writing: exit 0, 396 pictures; change2_check.py: framecheck finds 318 errors. swap.py: replaced after finding: exit 0, 88 pictures, data of the other file; framecheck: 0 frames, 354 errors. page_grow.py: the page's job on a growing copy: kind good, 3.89 s of 6.61 s.
- **核对人怎么看**：write() opens the path a second time (IndexRebuildRun.swift:959) and nobody compares size or date with the start. A file that is still growing is repaired up to where it was and called good. Rare: somebody has to pick a file that is still being copied.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b27.py (line 2588, reference 2574, plain append at 20 MB/s): command line exit 0 with 93 of 293 pictures; page kind=good with 118. The overwritten and replaced files I did not repeat; line 959 leaves no doubt.
- **改法（核对人）**：IndexRebuildRun.swift: after f = try MediaFile(path: brokenPath) in run(), keep fstat(f.fd, &atFirst). In write(), call f.noCache() and read from f instead of opening 'source' (959-964). After the fsync (973), fstat(f.fd) again; if st_size or st_mtimespec differ, throw RebuildError(.read, "修的时候，这段坏视频变了：有别的程序在改它。等它弄完，再修一次。", code: 0, path: brokenPath). Compare the modification date, not st_ctime: that one also moves when only a name or attribute changes, and the repair would then fail for nothing. VideoRepair.swift:619: '变短了' -> '变了'. Tried: growing file -> exit 2, page '修的时候，坏视频变了 …'; the whole file as before in 0.65 s. Test again: stop while writing, a file that gets shorter, speed with a large clip.
- **改法（检查人，参考）**：In write() read from the handle f that the search used, and after fsync compare its fstat (size, change date) with the values at the start. If they differ, end with the existing read error of code 0 ("有别的程序在改它。等它弄完，再修一次").

## 36. One damaged block in an iPhone ProRes picture smaller than about 1.1 MB turns the picture into seconds of noise in the sound track, and the program says 修好了.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:543 (farthest = 1 MiB + sound + borders) and :555 (any gap up to that counts as sound); soundRounds :599-660 then accepts any bytes when there is one sound track
- **会怎样**：A picture whose head is hit is no longer recognised. The gap it leaves is shorter than `farthest`, so it is handled as a piece of sound. With one stereo track: rc 0, '修好了：95 帧，3.17 秒，声音 8.16 秒'. 5.2 s of picture bytes are played as noise, all later sound is 5.2 s late, and the missing picture is not mentioned. framecheck finds 0 errors, so by VideoRepair.swift:734-749 the page shows 修好了. With two sound tracks the noise is about 0.5 s in both tracks (rc 1), or the picture is missing without a word (rc 0). The guide promises that behind damaged places picture and sound still match (docs/SOP.md:422). The author's one-track clips are 4K with 2.5-4 MB pictures, larger than the limit, so his tests could not show it.
- **多常见**：Needs damage in the middle of an iPhone ProRes recording, in a part no spare index covers, with small pictures: 1080p (the only ProRes size on 128 GB iPhones) or 4K Proxy from other apps. For those recordings a single bad 4 KB block is enough. 4K HQ (2.2-4.1 MB a picture in the 23 real clips) is not affected.
- **检查人的证据**：W=<review>/work/robust, D=the packaged exfat-doctor.
1) /usr/bin/python3 -I -B $W/scripts/one_block.py "$D" one_track_1080 4096 23 (1080p HQ, one 4 KB block of zeros, recording made with the app's own sample generator): all 5 damaged places rc 0 with 5.15-5.24 s of foreign sound; undamaged control is right. With 180 KB pictures: 17 of 18 places.
2) Real clip line 3031 (1080p60, two sound tracks, pictures 0.83-0.91 MB, all 438 below the limit): $W/scripts/real_two_tracks.py "$D" 3031 3031. Picture 119 hit: 0.47 s of picture data in both tracks. Picture 150 hit: rc 0, picture gone, nothing said.
3) 6,000 random damages compared with the true index (fuzz program in $W/copy_asan, command 'natural', logs nat_orig_*.log, 180 KB pictures): foreign sound without a word in 431 of 1,024 (one track), 138 of 990 (one track with spare indexes), 27 of 1,012 (two tracks).
- **核对人怎么看**：A gap of up to `farthest` (over 1 MB, line 543) between two pictures counts as sound (555), and soundRounds accepts any length. One bad block at the head of a picture below about 1.1 MB therefore becomes seconds of noise, with everything behind it late. For real users: ProRes in 1080p with one sound track, or very dark pictures. Pictures in 4K (1.7 MB and more in all clips here) are above the limit and are reported as a hole. For clips with two tracks the reviewer is wrong about 0.47 s of picture data in the sound: what I found there is silence put in, in step; but one lost picture is indeed not mentioned.
- **核对人的证据**：lib/t36b.py, made one-track 1080p file: 3 of 4 damaged pictures give rc 0, 5.2 s of picture data as sound, everything behind it 5.2 s late, page 修好了. lib/t36.py, line 3031 (two tracks), picture 150: rc 0, one picture lost, 修好了. With my change every such picture (20, 33, 47, 60; line 3031: 40, 100, 121, 150; dark pictures 3 and 5) gives rc 1 and one hole, all sound kept and within 0.03 s. Undamaged: nine cuts of lines 3013-3173 unchanged, and 180-picture pieces of lines 3174, 3176 and 3177 with the sound in several parts (64, 48, 24 pieces) give identical tables (lib/reg.py, split.py).
- **改法（核对人）**：NOT the reviewer's 'room' limit: his own build (robust/copy_fix) turns an undamaged piece of line 3174, reference 3168, into a film without any sound and with 15 holes (lib/split2.py; packaged: 64 of 64 pieces right), because one second of sound is often written in several parts there (1709 of 5376 gaps are above his limit). Compare with the sound that is due. In RecordingProfile.borders: `b.least = Int(vs.sizes.min() ?? UInt32(clamping: vs.frameBytes))`, and `let e = tracks[a].entry; b.plain = e.count >= 64 && mb32(e, 4) == 0x6C70_636D && mb16(e, 16) == 2 && mb32(e, 60) & 3 == 0`. listen() gets `_ scan: inout BorderScan` and `startLost: Bool = false`; `var ahead = b.ahead, bad = 0, lost: [(Int, UInt64)] = [], broken = startLost, adrift = startLost || place == nil && already == 0`; per gap: `while let x = breaks.first, x <= gap.pictures { broken = true; adrift = true; breaks.removeFirst() }; let expected = adrift ? Double(b.most) : beat.moments(gap.pictures) + ahead - Double(sound); var n = 0, rest = gap.from, picture = false; for r in try soundRounds(b, gap, first: first && rounds.isEmpty, expected: expected) ?? [] { guard try gap.open || Double(n + r.used) <= max(0, expected) + Double(b.most) || rounds.count >= 4 && smooth(r, b) else { picture = true; break }; rounds.append(Round(sound: r, pictures: gap.pictures, broken: broken)); n += r.used; sound += r.used; broken = false; rest = r.at; for s in b.sounds { rest = border(rest + UInt64(r.moments * s.bytes), b) } }; if n > 0, adrift { ahead = Double(sound) - beat.moments(gap.pictures); adrift = false }; if !gap.open, gap.to > rest, gap.to - rest > UInt64(b.least / 2) { picture = true }; if picture { lost.append((gap.pictures, gap.to - min(rest, gap.to))) } else if n == 0, !gap.open { bad += 1 }; if picture || n == 0 { broken = true; adrift = true }`. After the loop: the line under 17, `report.badSound += bad`, and merge `lost` into scan.breaks and scan.skipped, sorted by picture. smooth(r, b): false unless b.plain; read the first track's bytes of r and average |byte - the same byte one moment before| over the last byte of every moment, as signed numbers; true if the average is at most 20. (3,053 real pieces of sound: at most 4.8; picture data: at least 46, black pictures included; lib/noise.py, noise2.py.) border() is under 42. Text to copy: V/out/all_fixes.diff. Test again: t36.py, t36b.py, t17b.py, t37.py, split.py, t3178.py, reg.py, self-test.
- **改法（检查人，参考）**：Let a gap count as sound only if it is no longer than one round of sound needs: room = sum over tracks of (most*bytes rounded up to the border) + (others ? 4 : 1)*step. A longer gap goes into the existing 'foreign' branch. Tried in $W/copy_fix: the damage is reported as a hole, foreign sound without a word drops to 1 of 1,994, 1 of 1,953 and 15 of 2,053 cases, video self-test 36 of 36.

## 37. Damage before or over the first piece of sound of an iPhone ProRes recording leaves the sound of the whole recording out of step with the picture.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:810 (`if x.broken, sound > 0`), :772 (`var broken = false` even when the start is lost), called at :882
- **会怎样**：After a hole the sound is put back in step only if some sound has been laid already. The first piece of sound comes about half a second in, 27-32 MB behind the start in the two real clips. A hole before it, or one that swallows it, is never corrected: the sound stays early or late to the end. The program names only a hole of 0.1 s. When the first 8 MB behind the 'mdat' head are gone it says rc 0 修好了 and nothing else. docs/SOP.md:422 promises that picture and sound still match. DJI recordings are handled correctly (within 0.003 s).
- **多常见**：Every damage in roughly the first 30 MB of an iPhone ProRes recording. That is a few percent of random places in a clip of 1-3 GB and over 10 percent in a short clip. The effect covers the whole recording, and 0.4 s is clearly visible.
- **检查人的证据**：W=<review>/work/robust. $W/scripts/sync.py with the packaged program on copies of the first 170/200 MB of real clips; logs $W/logs/sync_3170.log, sync_3031.log, sync_real.log. Offset of the sound against the pictures after the 2nd second:
- line 3170: 8 MB of zeros over the first sound -0.383 s (rc 1); 8 MB before it +0.123 s (rc 1); first 8 MB behind the head +0.123 s (rc 0); first 40 MB +0.117 s (rc 1)
- line 3031, both tracks: 4 MB over the first sound -0.441 s; 4 MB before it +0.085 s; first 8 MB +0.152 s (rc 0)
- controls: undamaged and a hole in the middle, at most 0.003 s
Made-up recordings: +0.267, -0.235, +0.300 s.
- **核对人怎么看**：lay() puts sound and picture in step again only `if x.broken, sound > 0` (810), and a break before the first picture or the first piece of sound is never noted. If the start of the recording is lost, the first piece found is taken for the first of all, and everything stays out of step to the end. A lost start is one of the common ways a recording is damaged, and the guide promises that picture and sound behind a bad place still fit.
- **核对人的证据**：lib/t37.py, line 3170 with itself as reference, 200 MB, packaged program: 8 MB of zeros over the first sound -0.339 s, in front of it +0.167 s (rc 1, the hole is told but the rest stays out of step), over the first 8 MB of the data +0.167 s with rc 0 and 修好了, over the first 40 MB +0.161 s; damage in the middle is handled well. With the change: +0.001, +0.006, +0.006 and +0.001 s.
- **改法（核对人）**：Line 810: `if x.broken, sound > 0 || place != nil {`. In fromBorders call `listen(b, &scan, beat, first: place != nil, already: 0, startLost: place != nil && one.offset > dataStart + 2 * b.step)`, and in listen() start with `broken = startLost` and adrift as under 36: the first expected number is then unknown, and `ahead` is measured anew at the first piece. The reviewer's version of this point is the same and breaks nothing that I saw. Test again: t37.py; an undamaged clip and a piece from the middle (--piece) must stay as they are (reg.py, split.py).
- **改法（检查人，参考）**：Line 810: `if x.broken, sound > 0 || place != nil`. Line 772: start with broken = true when place != nil, already == 0 and the first picture found lies more than two borders behind dataStart. Tried in $W/copy_fix: the made-up cases are within 0.005 s and the real ones that were printed within 0.003 s, video self-test 36 of 36.

## 38. Black or very dark pictures of an undamaged ProRes recording are thrown out and played as noise.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:639 (smallest = a quarter of the reference's smallest picture), used at IndexRebuildRun.swift:527
- **会怎样**：A picture smaller than a quarter of the smallest one in the reference is not accepted as a picture. A fade to black, or a lens cap with the black level cut to zero, gives such pictures. In a recording that was only cut at the end, the black pictures vanish and their bytes become sound. One track: rc 0, 88 of 109 pictures, 5.93 s of sound for 2.93 s of picture, no hole reported. Two tracks: 89 of 110 pictures, rc 1 with only '有 1 小段声音认不出来'. The upper limit at :640 (3 x the largest) does the opposite harm when the reference itself is dark (proven from the code only).
- **多常见**：Rare with the iPhone's own camera: with +-2 steps of noise the same black picture has 803,904 bytes and passes. Likely only with really clean black. I had no real recording with such pictures.
- **检查人的证据**：W=<review>/work/robust. $W/scripts/fade.py with the packaged program (1080p HQ from Apple's encoder: 21 black pictures of 21,584 bytes among pictures of about 1 MB; bright reference). The limits that real clips give: 207,344 bytes for 1080p (line 3031), 550,340-809,144 bytes for the 4K clips measured.
- **核对人怎么看**：A picture smaller than a quarter of the smallest one of the reference is no picture for the program (IndexRebuild 639, IndexRebuildRun 527) and is then played as sound. Black or nearly black passages of an undamaged recording vanish and shift the rest, 修好了. Rare with a real phone: noise keeps dark pictures large, the smallest in the 24 clips here is 1.7 MB. But with a bright reference such as line 3175 the limit is 884 KB, above the 804 KB of the reviewer's dim pictures.
- **核对人的证据**：lib/t36b.py with the made fade files (pictures from 21,584 bytes to 1 MB): packaged program 89 of 110 pictures and 5.93 s of sound for 3.52 s, rc 0, 修好了; with two tracks 88 of 109, rc 1. With the change 110 of 110 and 109 of 109, sound exactly right.
- **改法（核对人）**：IndexRebuild.swift 639: `b.smallest = Int((vs.sizes.min() ?? UInt32(clamping: vs.frameBytes)) / 256)`. The head ('icpf', same width, height and header length, at a 16 KB border) protects well enough against false pictures. Test again: both fade files, reg.py.
- **改法（检查人，参考）**：Lower the limit to 1/256, or drop it and rely on ProResHead.fits (header length, width, height), as OwnIndex.walk already does. Tried with 1/256: 109 of 109 and 110 of 110 pictures, rc 0.

## 39. The gap in front of a spare index is taken for sound without any check: the program crashes, or puts up to 13 s of picture data into the sound.

- **级别**：bad_result_called_good（检查人原来写 crash_or_hang），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:578-580 (no test against `farthest`, none for 'is there a picture before it'); the trap follows at :944 (UInt64 of a negative number)
- **会怎样**：(a) If what is left begins in the last picture or sound in front of a spare index, the program dies with a Swift trap and writes nothing. This happens with --piece, and also without it when the start of the file with its boxes is destroyed up to there. (b) If the spare index and the head of the last picture before the next 'moof' are both damaged, the result is rc 0 '修好了：412 帧，17.17 秒，声音 30.44 秒': 13.4 s of picture data as noise, the rest late, nothing reported.
- **多常见**：(a) About 3.4 MB of every 400 MB, so roughly 0.9 percent of pieces cut out of a 4K recording at a random place. The window program mostly refuses files without any box, so this mainly meets the command line. (b) Needs two damaged places at the right spots: rare.
- **检查人的证据**：W=<review>/work/robust, D=packaged program.
(a) $W/scripts/realpiece2.py 3169 400080896 "$D" ...: pieces of real clip line 3169 that begin 98,304 to 3,276,800 bytes before the spare index die with SIGTRAP (rc -5); 3,407,872 and more are fine. $W/scripts/nostart.py "$D" 3169 400080896 3170 114688 1048576 3276800 3407872: the same without --piece.
(b) $W/scripts/two_blocks.py 3173 366002176 1110589440 "$D" 3169: first 1.25 GB of real clip line 3173 with two 4 KB blocks zeroed. Controls with one block are right.
- **核对人怎么看**：The gap in front of a box ('hoov', 'moof') is noted as sound without any test (578-580), unlike the gap in front of a picture. So a lost picture there becomes sound, and if the data begins shortly before a box, sound exists before the first picture and the program traps (944). Both need rare damage: a start that is lost up to at most 3.3 MB before a spare index, or damage on both the index and the last picture before it. The trap hits only the helper program, so the window should show 修复工具中途出错停下了; the wrong sound is called 修好了.
- **核对人的证据**：lib/t39.py with pieces of line 3169 that begin 65,536 to 3,276,800 bytes before its spare index: rc -5 every time, with --piece and with a zeroed start without --piece; from 3,407,872 bytes on fine. lib/t39b.py, line 3173 by 3169, with 4 KB of the spare index and the head of the last picture before the first 'moof' zeroed: rc 0, 382 pictures in 15.9 s, 28.9 s of sound, 13.48 s of it foreign, 修好了. With the change: rc 0 with 11 or 12 pictures, and rc 1, one hole, 15.5 s of sound.
- **改法（核对人）**：Lines 578-580: `if let g = gap { if pos - g <= farthest { if out.count > 0 || from > dataStart { out.gaps.append(.init(from: g, to: pos, pictures: out.count)) } } else if out.count > 0 { out.breaks.append(out.count); out.skipped.append(pos - g) }; gap = nil }`, together with the new listen() under 36. Test again: t39.py, t39b.py, recordings with a spare index and ProRes behind it (lines 3165, 3167, 3013).
- **改法（检查人，参考）**：At :579 use the same test as at :555 (short enough, and a picture before it or from > dataStart); otherwise record a hole. Tried in $W/copy_fix: pieces rc 0, case (b) reports the hole, video self-test 36 of 36.

## 49. A 10-bit H.264 drone clip repaired with an 8-bit reference (or the other way round) comes out in wrong colours, and the page says it is good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:291 (other bits = .close, and :280 .close 'works'); ClipLook.swift:24-42 (taken as second choice); Sources/ExFATDoctorApp/VideoRepair.swift:1122 (misfit says nothing), 732-754 (outcome)
- **会怎样**：Mavic 3 Pro, H.264, 3840x2160, 29.97. The decoder's settings (SPS/PPS) are only in the index, never in the stream, so the new index gets those of the reference. Step 1 says '参照视频也找好了', step 2 '自动选好了', the result is '修好了，逐帧检查没有错误' with a full green bar, no hint and no button '换个参照视频再试'. The pictures are pink and violet. Guide line 203 promises: '设置对不上的，会当场说哪里不一样'.
- **多常见**：People switch between Normal (8 bit) and D-Log/HLG (10 bit). A neighbour of the same depth and at least 3 s is preferred, so it takes a folder without one, or a reference picked by hand. Here line 1335 is the only 10-bit H.264 clip and the other 7 of this setting are 8 bit: if it broke, every possible reference on this disk would be wrong and be accepted without a word. The Pocket 3 (H.265) is not affected: its clips marked 8 and 10 have the identical decoder description (448 and 14 clips). Other models with H.265 in both depths: no pair here to try, but their settings are not in the stream either ($W/tools/inband.py).
- **检查人的证据**：W=<review>/work/page (same W in all findings). Broken = first 90,000,000 bytes of line 1335 (10 bit), beside it a copy of line 12391 (8 bit), which the page chose by itself: $W/bin/pagetest3 dest=$W/out/close2 broken=$W/media/close2/DJI_0011.MOV look step=1 png=close2_step1 step=2 png=close2_step2 step=3 start end say=B png=close2_result -> kind=good, 160 frames, errors=0. Same moments of original and result as macOS decodes them ($W/imgcmp/stills): mean difference 43-48 of 255; ffmpeg PSNR 13.9 dB. Side by side: $W/imgcmp/DJI_0011_side.png (left original, right repaired). Reverse (line 1208, 8 bit, reference line 1335): 17-21 of 255, also 'good', $W/imgcmp/DJI_0021_side.png. $W/tools/avcc.py: High 10 (6e) against High (64), the result carries the reference's. Command line: '修好了：avc1 3840×2160，160 帧，5.34 秒', exit 0.
- **核对人怎么看**：The most serious one. DJI's H.264 keeps the decoder's description only in the index, so the new file gets the reference's. fit() lets another colour depth through as .close (IndexRebuild.swift:291), the automatic choice takes it, the page says nothing, and the frame check finds no error because the pictures do decode, in wrong colours. SOP.md:203 promises that settings which do not fit are named. It needs somebody who switches between normal and D-Log/HLG in H.264. In the collection's own folders no automatic pair differs in depth (0 of 558).
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b49.py: line 1335 (10 bit), first 90 MB, beside it line 12391 (8 bit), chosen by the page itself: kind=good, 160 frames, 0 errors. The result's description says profile 100 / 8 bit instead of 110 / 10, PSNR against the original 13.3 dB, pictures pink and violet (V/png/b49_10with8_side.png, b49_10with8_result.png). Reverse (line 1208 with 1335): good, 21 dB. V/tools/nals.py: no parameter sets in the first pictures of the checked DJI clips. V/tools/depths.py: the Pocket 3's H.265 clips noted as 8 and as 10 bit all have a 10-bit description.
- **改法（核对人）**：IndexRebuild.swift: new case .otherBits in Fit ('works' stays false for it). Line 291 becomes: if bits == reference.bits { return .same }; return hevc == false && bits != nil && reference.bits != nil ? .otherBits : .close. A sentence in compare() (IndexRebuildRun.swift:137-146): "参照视频的色彩位数不一样：坏的是 … 位，参照是 … 位。", and one in misfit() (VideoRepair.swift:1126): "色彩位数不一样：坏的是 … 位，这段是 … 位。" + again. Only for H.264: line 1504 (note 8) with line 1460 (note 10) in H.265 comes out bit for bit right (PSNR inf, identical description) and must go on working. Tried: no longer chosen automatically, and by hand the page says why. Test again: Pocket 3 pairs of 8 and 10 bit, the automatic choice over the DJI folders, the author's settings tests, the self-test.
- **改法（检查人，参考）**：In fit(): for H.264 another depth does not work, with its own sentence ('色彩设置不一样：一段 10 位，一段 8 位'). Or compare the depth in the reference's avcC/hvcC with the broken clip's note, so the Pocket 3 stays allowed.

## 50. An iPhone ProRes clip repaired with a reference whose sound is stored differently gets noise instead of its sound, and the page says it is good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:732-754 (never compares r.sound with r.seconds), 782-786 (soundGaps do not count for another reference); Sources/ExFATCore/IndexRebuild.swift:293-295 (only picture size and header length are compared)
- **会怎样**：Result: 5.23 s of picture with a 30.3 s sound track of noise, turned by 180 degrees as well (direction copied from the reference). Page: '修好了，逐帧检查没有错误'. PCM sound can never cause a decoder error, so the check cannot notice. The other way round: 4.4 s of picture, 0.085 s of noise, page '修好了，有几小段没声音 … 有 7 小段声音认不出来，别的声音都在', no button for another reference.
- **多常见**：Only where a reference is used: broken off within about 10 s, or no spare index (here lines 3014 and 3031 of 24 ProRes clips). 19 clips here have one 16-bit track, 5 have two 32-bit tracks, in different folders; I put copies side by side. Two phones or another sound setting give the same.
- **检查人的证据**：Broken = first 479,674,368 bytes (60 %) of line 3014 (two 32-bit sound tracks, no spare index left), beside it a copy of line 3162 (one 16-bit stereo track), chosen by the page itself: $W/bin/pagetest3 dest=$W/out/pr broken=$W/media/pr/IMG_0001.MOV look start end say=P1 png=pr_result -> kind=good, 157 frames, errors=0. /usr/bin/python3 -I -B $W/tools/sound_match.py 3014 $W/out/pr/IMG_0001_修复.MOV: 1 of 524 compared moments has the original sound. Command line: '修好了 … 5.23 秒，声音 30.25 秒', exit 0. Reverse: $W/media/pr_b.MOV (line 3162 at 50 %) with reference line 3014.
- **核对人怎么看**：PCM sound can never cause a decoder error, and nothing compares the length of the sound with the picture. With a reference whose sound is stored differently, the result is noise and the page is green. It needs an iPhone ProRes clip without a spare index and a reference from another app or phone. No automatic pair in the collection differs in sound, so in practice it is a reference picked by hand or mixed folders.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b50.py: line 3014, first 300 MB, reference 3162 -> kind=good, 3.2 s of picture, 18.24 s of noise (rms 4844 against 1691, correlation -0.005), command line exit 0. Reverse: '有 5 小段声音认不出来，别的声音都在' with 0.09 s of sound left. Right reference (3013): correlation 1.000. V/tools/b50s.py: in about 44 right repairs of the 24 ProRes clips the sound is 0.10 to 0.51 s shorter than the picture, never longer.
- **改法（核对人）**：IndexRebuildRun.swift, directly after 'let rounds = try listen(…, already: 0)' (about line 882, make it var): let heard = Double(rounds.reduce(0) { $0 + $1.sound.used }) / rate, seen = Double(video.count) * picture; if heard > 1.2 * seen + 1 || report.badSound > rounds.count { rounds = []; report.badSound = max(1, scan.gaps.count) }. Together with the noSound change of 51 the page then says '画面修好了，没有声音' and offers '换个参照视频再试'; exit 1. The reviewer's two-sided limit (0.5 s or 5 % longer or shorter) would call right repairs of short remains wrong. Tried: 22 of 22 right references unchanged, all 4 wrong ones now without sound. Test again: cuts inside a piece of sound, holes, the two-track clips, the self-test's iPhone part.
- **改法（检查人，参考）**：When the sound is more than about 0.5 s / 5 % longer or shorter than the picture: not good, but '声音不对，换个参照视频再试'; count soundGaps in otherReferenceHelps. Better: compare the sound tracks' format before starting.

## 51. With a reference that has no sound the repaired video loses all its sound, and the page does not say so.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:745 with 1185 (wantsSound is asked of the reference only), 782-786; VideoRepairView.swift:606; Sources/ExFATCore/IndexRebuildRun.swift:268
- **会怎样**：iPhone ProRes: '修好了，逐帧检查没有错误', full green bar, no hint at all, although the file has no sound track. DJI: '修好了，有几小段没声音 … 有 46 小段声音认不出来，别的声音都在', although there is no sound track at all. No button '换个参照视频再试' in either case. Guide: '没认出声音、只有画面的，也会写明'.
- **多常见**：Cameras write clips without sound for time-lapse or slow motion, recording apps with the microphone off. No such clip among the DJI and iPhone ProRes clips here; the references were made by hand.
- **检查人的证据**：ProRes: $W/bin/pagetest3 dest=$W/out/silentpr broken=$W/media/pr_b.MOV ref=$W/media/silent/PR_REF.MOV look start end say=SP png=silent_prores log=2 -> kind=good noSound=false soundGaps=0; the only track of the result is apch (132 pictures). The reference is a copy of line 3162 whose sound track was taken out of the index ($W/tools/silent.py). DJI: line 2859 cut to 90 %, neighbour = copy of line 2478 without its sound track, chosen by the page itself: $W/bin/pagetest3 dest=$W/out/silent broken=$W/media/silent/DJI_0001.MP4 look start end say=Q png=silent -> noSound=false soundGaps=46; tracks hvc1, djmd, dbgi, tmcd.
- **核对人怎么看**：wantsSound asks the reference only (VideoRepair.swift:745 with 1185). ProRes: green, although the file has no sound track. DJI: '别的声音都在', although there is none at all. SOP.md promises that a result with pictures only is named as such. Rare: no DJI or iPhone pair in the collection mixes clips with and without sound; the references were made by hand, by the reviewer and by me. Step 2 does show the chip '没有声音'.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b51.py (sound tracks of the reference's index turned into 'free' in a copy): line 3014 with 3013 -> kind=good, the result has only the picture track; line 2588 with 2574 -> partial, soundGaps=117, '有 117 小段声音认不出来，别的声音都在', no sound track.
- **改法（核对人）**：VideoRepair.swift:745: (wantsSound || r.sound != nil || r.badSound > 0) && no audio stream with frames. For ProRes, in fromBorders before 'let silent = …': if b.sounds.isEmpty, Double(scan.gaps.reduce(0) { $0 + $1.to - $1.from }) > 150_000 * picture * Double(video.count) { report.badSound = scan.gaps.count }. An iPhone's notes alone take at most 66 KB per second in the 5 clips I measured, 16-bit stereo takes 192; a mono track would slip through. Tried: both cases now '画面修好了，没有声音' with '换个参照视频再试'. Test again: drones that record no sound must stay silent about it (badSound 0), and all 24 ProRes clips.
- **改法（检查人，参考）**：noSound = (wantsSound || r.sound != nil || r.badSound > 0) && no sound track; for ProRes also when the reference has no sound but much lies between the pictures. Prefer a neighbour with sound in ClipLook.reference.

## 52. A partial result of the old way turns into '修好了，逐帧检查没有错误' as soon as the broken video is moved, trashed or its disk ejected.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:707 and 714 (fileSize(broken) is asked again at every drawing), 322-325 (0 when the file is gone)
- **会怎样**：Before: '只修出一部分', 3.9 of 6.0 s, '后面约 2 秒没认出来 … 原视频先别删', button '换个参照视频再试'. After the broken file has gone: '修好了，逐帧检查没有错误', full green bar, hint and button gone. Any redraw (technical details, another step or page) does it.
- **多常见**：Sony, Ninja and all others that go the old way, whenever something is missing and the person tidies up or ejects the card while the result is still shown.
- **检查人的证据**：$W/media/sony_d.MP4 (made from line 1531 with tools/sony_hole.py), reference a copy of line 1533: $W/bin/pagetest3 dest=$W/out/gone broken=$W/media/sony_d.MP4 ref=$W/media/ref/sony_ref.MP4 look start end say=D1 png=d_before "mv=$W/media/sony_d.MP4|$W/media/sony_d_moved.MP4" say=D2 png=d_after "mv=$W/media/sony_d_moved.MP4|$W/media/sony_d.MP4" -> D1 kind=partial unknown=2.08, D2 kind=good unknown=nil. The same in 1.2.2 (bin/page122; VideoRepair.swift:584 there). Not for DJI and iPhone (rebuild-index reports the numbers itself).
- **核对人怎么看**：Lines 707 and 714 of VideoRepair.swift ask for the broken file's size at every drawing, and fileSize gives 0 when the file is gone. Ejecting the card after the repair is the natural next step, and then the warning turns green. Only for the old way (Sony, Ninja and others). 1.2.2 has the same.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b52c.py: 64 of the 90 pictures of line 1535 with other data behind, reference 1537. Before: kind=partial, unknown=1.07 s, button '换个参照视频再试'. After moving the broken file: kind=good, hint and button gone.
- **改法（核对人）**：VideoRepairJob: private let brokenBytes: UInt64, set in init with brokenBytes = fileSize(broken), used in lines 707 and 714. Tried: the result stays '只修出一部分' after the move. Test again: an ordinary Sony cut stays green.
- **改法（检查人，参考）**：Remember the broken file's size once in the job when it starts and use that.

## 53. When the rest of the broken file is empty, the page says '修好了' and does not mention that the greater part is missing.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real；同 [26]
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:732-754 (r.blankAtEnd is never read), 712 and 718 (old way); VideoRepairView.swift:594-609; Sources/ExFATCore/IndexRebuildRun.swift:72 and 85; Sources/exfat-doctor/main.swift:506-548
- **会怎样**：A file of 1.5 MB data and 100 MB of zeros gives 1 picture and '修好了，逐帧检查没有错误 0.0 秒 1 帧' with a full green bar. 8.4 MB + 40 MB of zeros: '修好了 0.8 秒 46 帧' (the estimate from the reference would be 4.0 s). The program knows it ('blankAtEnd':true in its JSON) but neither page nor command line says it. For empty parts in the middle the page does say '… 是空的 … 重新拷一次再修', the one useful advice here.
- **多常见**：Interrupted copies whose file already has its full length (README.md:150 describes exactly such files from version 1.2.1 and older), and cameras that take the room before they fill it.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/d broken=$W/media/mav/DJI_0001.MOV look start end say=Z2 png=dblank_mavic log=3 (first 1,500,000 bytes of line 1203 + 100 MiB zeros, reference line 1316) -> kind=good frames=1; pictures $W/png/dblank_mavic.png, dblank.png (line 2859, first 8,442,915 bytes + 40 MiB zeros), dblank_one.png. Command line: '修好了', exit 0. The old way has the same rule, as in 1.2.2.
- **核对人怎么看**：The same defect as 26, seen from the page: r.blankAtEnd is never read, and because the kind is .good, 'hardlyAnything' (VideoRepair.swift:403) cannot speak up either.
- **核对人的证据**：V=<review>/work/verify_c. V/tools2/b53b.py: first 1,500,000 bytes of line 1203 and 100 MB of zeros, reference 1316: kind=good, 1 frame, 0.02 s; command line '修好了 … 1 帧', exit 0. V/tools2/b53.py, the same with line 2588: '画面修好了，没有声音', 8 frames.
- **改法（核对人）**：See 26. Tried: both cases now '几乎没修出来' with the hint about the empty rest, and the drone case gives exit 1 on the command line. No separate 'never good when hardly anything came out' rule is needed: once the loss is counted, the existing rule works. The old way should not get the rule, because Sony reserves up to 66 MB of blank room.
- **改法（检查人，参考）**：A hint whenever a large empty part follows: '文件后面约 N MB 是空的：原盘还在的话，重新拷一次再修', and never .good when hardly anything came out.

## 54. Pictures of another recording that lie behind the own ones are put into the repaired video, and the page presents them as the intact rest.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:296-313 (goes on at the next group, whatever recording it is from); Sources/ExFATDoctorApp/VideoRepairView.swift:605
- **会怎样**：DJI: 257 of 546 pictures (47 %) are from another clip. Page: '只修出一部分 9.1 秒 … 修出来的这段能正常播放。中间约 0.5 秒坏了，画面直接跳到后面完好的地方。' Command line: '修好了 … 4.8 秒处：原来这里约有 0.5 秒认不出来'. ProRes: the last 0.9 s of 3.9 s are foreign, '中间约 0.1 秒坏了'. Nobody says that the rest may be an older recording.
- **多常见**：Possible on every reused card: what lies behind the last written place is usually an older clip of the same camera with the same settings, and it gets into the file when its length was set too large (power loss, repair tools, recovery programs). Made by hand; not seen in the real broken clips here. The page does show yellow ('只修出一部分'), not green.
- **检查人的证据**：/usr/bin/python3 -I -B $W/tools/oldtail.py old/DJI_0003.MP4 2609 60 11025 100 60 (60 MiB of line 2609 + 60 MiB of line 11025); $W/bin/pagetest3 dest=$W/out/old broken=$W/media/old/DJI_0003.MP4 ref=$W/media/turn/DJI_0003.MP4 look start end say=OLD png=old_dji; $W/tools/whose.py: pictures 0-288 own, 289-545 the other's. ProRes: lines 3162 + 3161, png/old_prores.png, old_prores.txt. Foreign data in the middle: png/foreign.png (75 errors, but no word about foreign pictures). It can be recognised: every DJI note carries a running number (field 3.1.1) and a time (3.1.2). $W/tools/running_numbers.py: at the junction number 288 -> 480 but time 395.302 s -> 19.869 s, while in the real damaged recording line 12288 both go on together across the hole (99 -> 150, 71.378 -> 73.080 s).
- **核对人怎么看**：Worse than reported. In about half of my joins no gap is reported at all. When a group of the other recording starts within reach of the last own one, it is taken as 'own, behind a piece of sound that could not be read' (IndexRebuildRun.swift, 'next = next ?? likely'). The page then says '修好了，有几小段没声音 … 别的声音都在' with a full green bar. All cases were made by hand. The one really damaged DJI recording here, line 12288, goes on with its own pictures.
- **核对人的证据**：V=<review>/work/verify_c. V/tools2/b54g.py, 14 random joins of lines 2588 and 2582 with the packaged program: 43 to 84 foreign pictures each, in 7 of 14 no gap, only badSound 1. V/tools/b54h.py and V/png/b54h_12980297.png: the page as quoted, 155 pictures, 80 of them foreign (the join: b54h_12980297_join.png). 15 joins in 5 DJI settings (V/out/b54k.txt): 3 without a gap. ProRes, V/tools/b54p.py, lines 3162 and 3161: 6 of 6 joins at 32 KB borders take in 20 to 21 foreign pictures without a gap; the frame check only marks the torn picture. V/tools/notes.py: in 11 DJI clips the notes count the pictures (3.1.1) and tell the time (3.1.2) from start to end.
- **改法（核对人）**：DJI: a function sameRecording(first, last, now) that reads fields 3.1.1 and 3.1.2 of the first note. Both must grow, and the time must fit the count within max(0.5 s, 10 %); notes without these fields count as the same recording. Ask it in two places: before 'likely' is accepted (if not the same, go on as with a lost trail, so a gap is recorded), and for every gap, stored as Gap.other. The page then adds "从 X 秒起，接上的是另一段视频的画面（盘上以前录的）。不要的话剪掉。" and the command line the same. About 25 lines, exact in core.diff and page.diff. Only say it: the reviewer's 'end there' would throw away the own rest when the foreign data lies in the middle or at the start. ProRes frames carry no such number, so there only a sentence in the guide helps. Tried: 14 of 14 and 15 of 15 joins recognised. 10 damaged clips in 5 settings gave the same result as before with no false alarm, and line 12288 is not flagged. Test again: the author's 41 damage patterns (I did not rerun them), clips over 4 GB, the self-test.
- **改法（检查人，参考）**：At every junction compare number and time in DJI's notes: if they do not go on together, end there or say '后面接上的是另一段视频'. For ProRes at least a hint: '后面接上的画面请看一眼，可能是盘上以前的视频'.

## 71. The sound of a whole iPhone ProRes film is up to half a second out of step when the beginning of the file is overwritten, and nobody is told.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:772 (broken starts as false although the start is lost) and :810 (if x.broken, sound > 0)
- **会怎样**：Clips without a spare index: if the start of the data is lost, or a hole lies in front of or on the first piece of sound, the first piece that is found is laid at film time 0 and never aligned with the picture. Everything behind it stays out of step to the end of the film. rebuild-index ends with code 0 as long as less than 0.5 s is lost at the start. The page calls it repaired ("修好了，逐帧检查没有错误") when less than 0.2 s is lost; above that it only says that the opening is missing. Nothing mentions the sound. SOP:422 promises that picture and sound behind a damaged place still fit.
- **多常见**：Only iPhone ProRes without a spare index (cut within about the first 10 s, or the spare index destroyed) whose beginning is damaged. Then nearly every time: 22 of 22 cases were off, 19 of them by 0.1 s or more. With more than about 1 MB lost the page first tries untrunc and offers the new way afterwards.
- **检查人的证据**：Packaged program, sound compared with the original's own index. W = <review>/work/others. (1) W/startlost.py, logs W/startlost_3031.log, _3014.log, _3165.log: the first X MB zeroed, 22 cases on three clips, sound 0.04 to 0.485 s late for the whole film, framecheck 0 errors in all 22, exit 0 in 9 of them. Examples: 3031 first 26 MB zero = exit 0, 0.483 s late; 3031 first 10 MB zero = exit 0, lostAtStart 0.195, 0.2 s late. (2) W/prodmg.py, W/prodmg.log: first piece of sound overwritten = 0.28 to 0.44 s early (3014 with reference 3013: 1 MiB of zeros = -0.441 s). (3) W/seg.py 3031:3031 3780000,16418692,zeros: hole in front of the first piece of sound = +0.317 s to the end. DJI clips with a damaged start (632, 1525) stay in step (0.003 to 0.006 s). The page's words are read from VideoRepair.swift:734-750 and VideoRepairView.swift:557; the window was not started.
- **核对人怎么看**：listen() starts with broken = false even when the first picture found does not lie at the start of the data, and lay() moves a stretch only if sound was already laid. So with a damaged beginning the first piece of sound is put at 0 whatever picture it belongs to, and the whole film is out of step by 0.1 to 0.8 s. Nobody is told, and for small losses the exit code is 0. Only ProRes without a usable spare index.
- **核对人的证据**：P = <review>/work/verify_a, P/w17.py and earlier scripts. Start wiped except its first 36 bytes: line 3031 cut at 150 MB with 5/10/26/40 MB wiped: +0.10/+0.183/+0.483/+0.224 s for the whole film, exit 0 up to 26 MB, page good for 5 and 10 MB. 3014 with 3013: +0.133/+0.467 s. 3165 with 3164: +0.195/+0.445 s. First piece of sound overwritten: 3014 and 3170 -0.508 s, 3165 -0.477 s, 3031 +0.82 s. A hole in front of the first piece of sound: +0.415 to +0.467 s up to the end in all four clips. If the wipe starts at byte 0 it is in step.
- **改法（核对人）**：The reviewer's change is right and breaks nothing I could find. Built and tested (fixes.diff in <review>/work/verify_a). listen(): var broken = first && (scan.pictures.first?.offset ?? 0) > dataStart + 2 * b.step. lay(): if x.broken, sound > 0 || place != nil {. Result: 0.001 s off for a wiped start, at most 0.085 s for an overwritten first piece, in step behind the hole in the third case.
Test again: genuine cuts must stay identical (done, 175), --piece (place == nil) must keep its behaviour, and add a ProRes clip with a damaged start to the self-test.
- **改法（检查人，参考）**：In listen() start with broken = first && first picture offset > dataStart + 2 * step, and in lay() change the condition to x.broken, sound > 0 || place != nil. Tried in my own copy together with the next fix (W/prores_sound_fix.diff): all 22 cases then within 0.032 s, 8 undamaged pairs give byte-identical results, self-test 36 of 36.

## 72. In an iPhone 1080p ProRes clip without a spare index, a zeroed picture is taken for a piece of sound; all sound behind it is 0.8 s late and the result is called good.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real；同 [7]
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:713-714 (soundRounds, two sound tracks: no upper limit for the length of a piece)
- **会怎样**：With two sound tracks (the iPhone's own camera app) any gap of up to about 1.4 MB that ends at a 16 KB border is accepted as one piece of sound. One destroyed picture becomes 0.8 to 1.3 s of noise in the sound track, one picture is missing, and all sound behind it comes 0.8 s late. The report says holes 0, lostInside 0, badSound 0, exit 0. framecheck finds nothing, because PCM has no errors. The page would say "修好了，逐帧检查没有错误".
- **多常见**：Only iPhone camera ProRes with small pictures (1080p) and no spare index for the damaged part (first ~10 s, or behind the last spare index), with a stretch of zeros of about half a picture. Such stretches of zeros are what unreadable places leave in a copy. Rare, but silent.
- **检查人的证据**：Packaged program, clip 3031 cut at 150 MB, reference 3031 itself (the only such 1080p clip in the list). W/zero1.py 3031:3031 (W/zero1_3031.log): 512 KiB of zeros on one picture far from any sound: 3 of 3 exit 0, holes 0, 0 framecheck errors, sound +0.80 s to the end. W/sounddmg.py (W/sounddmg_3031b.log): 512 KiB or 1 MiB of zeros beginning inside a piece of sound: 4 of 4 the same, +0.823 s. W/clusters.py 3031:3031 60 7 (W/clusters_3031.log), 60 random damaged stretches of 1 to 8 clusters of 256 KiB: 8 end with the sound 0.5 to 0.8 s off without a word about it, 1 of them called good; 6 of the other 7 also have exit 0 and just one decoder error. The 4K30 clip 3014 was right in 34 of 34 tries because its pictures are larger than the gap limit (line 543).
- **核对人怎么看**：The same defect as id 7, reached with a smaller hole: 512 KiB of zeros on one picture of a 1080p clip are read as a longer piece of sound, because line 713 tries lengths without an upper limit. Everything behind is 0.8 s late, with exit 0 and the page good.
- **核对人的证据**：P = <review>/work/verify_a, P/w21.py and P/w11.py. Line 3031, 512 KiB of zeros at 36995072, 43417600 or 100466688: 3 of 3 exit 0, sound 0.80 s late to the end, framecheck 0 errors. Example: 160 pictures, 2.67 s, with 3.29 s of sound.
- **改法（核对人）**：The same change as ids 5 and 7 (fixes.diff in <review>/work/verify_a): let longest = first ? 2 * b.most : b.most + b.grid, as the upper limit wherever soundRounds tries lengths. The reviewer limits only line 713; do it in the branch for one sound track and in the 'nothing but zeros' branch as well, otherwise clips with one track keep the fault.
Result: exit 1, at most 0.018 s off. 65 random holes in 3031: 3 were more than 0.1 s off before, none after. Random holes in 3170, 3165 and 3014 (86): none worse, at most 0.127 s off and then with exit 1.
Test again: clips with one and with two sound tracks, and the first piece of sound.
- **改法（检查人，参考）**：Line 713: accept only lengths up to b.most + b.grid (first piece: 2 * b.most); longer gaps then count as a break. Tried (W/prores_sound_fix.diff): the 60 random cases are all right and the first-piece case too (W/clusters_3031_fixed3.log, W/prodmg_fixed3.log).

## 74. A reference with another colour depth is accepted without a word; an H.264 clip then has wrong colours and is called repaired.

- **级别**：bad_result_called_good（检查人原来写 bad_result_called_good），核对人 a：real；同 [9]
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:291 (bits == reference.bits ? .same : .close) and Sources/ExFATDoctorApp/VideoRepair.swift:1122 (case .same, .close: return nil)
- **会怎样**：The H.264 stream of the Mavic 3 Pro carries no parameter sets of its own, so the decoder uses those of the reference. With a reference of the other depth every picture is decoded wrongly (pink cast), but exit code, holes and framecheck are all clean. SOP:203 promises that settings which do not match are named on the spot. ClipLook.reference would also choose such a clip by itself when the folder has no better one.
- **多常见**：Rare: 1 of 8 H.264 clips of that camera in the list is 10 bit, and its folder offers no automatic reference, so it needs a hand-picked one. With H.265 the only automatic case (2444 with 2443) is harmless.
- **检查人的证据**：1335 (10 bit) repaired with 1205 (8 bit): exit 0, 270 pictures, framecheck 0 errors. Apple's decoder, original against repaired, 60 pictures: mean difference 46.1 of 255, worst 49.5. The other way round, 1205 with 1335: 20.4, worst 21.0. Control, 1335 with itself as reference: 0.0. Run with W/av/close.sh, log W/av/close.log, pictures W/av/orig_1335.png and W/av/new_1335.png. W/nals.py shows that the stream has no parameter sets.
- **核对人怎么看**：The same defect as id 9, found independently: .close counts as fitting although an H.264 clip of another depth cannot be read with that description. Harmless for H.265, where both depths have the same description.
- **核对人的证据**：P = <review>/work/verify_a. The same runs as id 9: line 1335 with reference 12391 and line 1205 with reference 1335 give exit 0, framecheck 0 errors and wrong colours (mean value 110 to 156, and 25 to 6). With a fitting reference the difference is 0.0.
- **改法（核对人）**：See id 9: refuse in ClipHead.fit only for hevc == false, with a sentence that names both depths. The reviewer's proposal is the same and breaks nothing as long as H.265 stays out of it.
- **改法（检查人，参考）**：In ClipHead.fit return a mismatch for DJI H.264 (hevc == false) when the bits differ, with a sentence that names both depths.

## 43. One damaged or hostile length (64 bit, within 8 of 2^64) in a chosen video or in any neighbour in its folder ends the whole window program.

- **级别**：crash_or_hang（检查人原来写 crash_or_hang），核对人 b：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:418 (`while pos + 8 <= f.size`); reached from ClipLook.of (VideoRepair.swift:998, :1092) and ClipLook.reference(for:) (VideoRepair.swift:1023, up to 120 neighbours), both inside the window program
- **会怎样**：pos becomes 2^64-1...2^64-8 and pos + 8 overflows: Swift trap. On the command line only the helper process dies. In the window program the code runs in the app itself, so the app would vanish. The file check on the neighbouring tab is safe with the same files and even recommends this page.
- **多常见**：Very rare by accident: the length field must read 1 and the next 8 bytes nearly all 0xFF. Rescued folders with foreign content are where it could happen.
- **检查人的证据**：W=<review>/work/robust. Packaged: exfat-doctor clip-info $W/data/t64_top_minus8.mp4 (also t64_top_minus7, t64_allones_first, t64_fits_to_top, q64_fits_to_top.mov): rc 133. Neighbour search: $W/copy_rel/.build/release/probe search $W/data/neigh/DJI_0002_D.MP4 (a small program around the unchanged library): rc 133 as soon as a 2 MB neighbour DJI_0001_D.MP4 with such a length lies beside it. The window program itself was not started.
- **核对人怎么看**：`while pos + 8 <= f.size` (MovieIndex 418) traps when a box with a 64-bit length ends within 8 bytes of 2^64. Looking at a chosen video, and at its neighbours in the search for a reference, happens inside the window program, so the whole window ends. It needs the bytes 00 00 00 01, a name, and then a length of FF FF FF FF FF FF FF F8 or more at the right place: practically only made files. I keep the crash label because it takes the window down and the change is one line.
- **核对人的证据**：lib/t43.py: clip-info and rebuild-index of the packaged program end with rc -5 for a box that ends at 2^64 - 8 or behind it; the reviewer's five files end with rc 133. With the change clip-info gives rc 0 and rebuild-index rc 2 with a message; framecheck --probe was never affected. I did not start the window program; that it does this inside itself is read from the code.
- **改法（核对人）**：MovieIndex.swift 418: `while f.size >= 8, pos <= f.size - 8, out.count < limit {`. Test again: t43.py and the reviewer's five files.
- **改法（检查人，参考）**：`while f.size >= 8, pos <= f.size - 8, out.count < limit`.

## 57. The page asks the disk on the main thread at every drawing, so a disk that does not answer freezes the window, the button '停止' included.

- **级别**：crash_or_hang（检查人原来写 crash_or_hang），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:328-332 (sameFile) through 1108-1110 (referenceProblem), 707/714, 756 (outputExists), 1261-1263 (every change of the job redraws the page); VideoRepairView.swift:77-79 (asked twice per drawing)
- **会怎样**：Every drawing of step 3 asks for both videos 4 times, the step dots 8 times more; during a repair the page is redrawn 13-17 times in 5 s. With 1 s per answer one drawing takes 4.1 s, the dots 8.0 s: the window hangs all the time. The app's own comment (VideoRepair.swift:283-285) says that the exFAT driver stalls while a helper reads, and other pages were moved off the main thread for this reason (JobViews.swift:32-34, Model.swift:92).
- **多常见**：A sleeping, dropping out or very busy external disk, which is what the users of this app have.
- **检查人的证据**：SLOWPATH=/media/pr/ SLOWMS=1000 DYLD_INSERT_LIBRARIES=$W/interpose/slowdisk2.dylib $W/bin/pagetest3 dest=$W/out/m broken=$W/media/pr/IMG_0001.MOV ref=$W/media/pr/IMG_0002.MOV look start wait=0.5 slow render=1 dots fast stop end (SLOWLOG=1 lists the questions). The slow disk was simulated by delaying stat(); no real hanging disk was used. Same in 1.2.2.
- **核对人怎么看**：referenceProblem compares the two files with stat() at every drawing (VideoRepair.swift:1110, 328-332), and outputExists and the size do the same, all on the main thread. On a disk that answers late the window stands still, '停止' included. Seen only with a simulated slow disk. 1.2.2 does the same.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b57.py with the reviewer's method in my own copy: 35 and 34 stat() calls for the two videos on the main thread in one short run. With 0.3 s per answer the dots take 2.4 s and one drawing of step 3 1.2 s, while about 14 redraws are asked for in 3 s. No real hanging disk was used.
- **改法（核对人）**：Compare the two files once, in the background, when one of them is chosen (compareVideos() and the stored sameVideo, called in setBroken and setReference; referenceProblem reads only that). Make outputExists a stored value set in keepOutput(), brokenBytes as in 52, and let brokenReadNote use the volume remembered in setBroken. Exact lines in page.diff. Tried: 10 calls on the main thread in the whole run, none of them while a repair is drawn; with the slow disk dots and drawing take 0.00 s; the same file as the reference is still refused. Test again: choosing a reference first and the broken video afterwards.
- **改法（检查人，参考）**：Compare the two files once when one of them is chosen and store the answer; remember the size and 'the output is there' in the job.

## 11. iPhone: when the first bytes are lost, the program says there is no spare index, although it is there and would restore almost everything.

- **级别**：fails_needlessly（检查人原来写 fails_needlessly），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:113 (only 'if let place') and 1076 (guard isFromApple), src/Sources/ExFATCore/ClipLook.swift:17
- **会怎样**：The spare index is only looked for when the head of the file can be read. If the first cluster or just its first 416 bytes are overwritten, the user is told '这段视频里没有备用索引，要有一段参照视频才能修。', which is not true. With a reference: '这种相机的视频不是这样排的，这个办法修不了。'. So nothing is repaired.
- **多常见**：Rare: head and index must both be lost. Folder data written into a file land at the start of a cluster, so the first cluster can be hit.
- **检查人的证据**：F = <review>/work/find, packaged program. start_lost.py 3061 416 0.9 - and start_lost.py 3061 131072 0.9 -: clip-info '看不出来', exit 2 with the first sentence; with 3057 instead of '-' the second one. The same file with its start intact: exit 1, 1500 pictures, 50.02 s, framecheck 0 errors.
- **核对人怎么看**：OwnIndex is only looked for when DataPlace finds the file's head. Without it the program says '这段视频里没有备用索引', which is untrue, although the spare index is intact and its places count from the start of the file. Rare, because head and index must both be lost.
- **核对人的证据**：P = <review>/work/verify_a, P/w7.py 11, P/w10.py, P/w28.py. Line 3061, size 102000000, first 416 or 131072 bytes zero: clip-info '看不出来', rebuild-index exit 2 with that sentence. With the fix 1500 pictures, 50.02 s, even without the first 4 MiB; the only errors are at 0.00 to 0.07 s. Line 3166 (ProRes) without its first 128 KiB or 30 MiB: 120 pictures.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). OwnIndex.find takes place: DataPlace? and uses start = place?.start ?? 0, stop = place?.end ?? f.size. make(): if !options.piece, limit == nil { … } instead of if let place. write() puts a new 'ftyp' in front when the head is gone. ClipLook.of no longer returns early: let place = try DataPlace(f); own = try OwnIndex.find(f, place, all: false, …); head = try place.flatMap { try ClipHead.of(f, $0) }. If there really is none: '这段视频的开头坏了，看不出是什么设备拍的，要有一段参照视频才能修。'
Result: clip-info says '里面有备用索引' for 3061, 3166 and 12395 without their start, and still '看不出来' for DJI. Pictures in the lost part are counted as bad (id 6).
Test again: --piece must not use a spare index (its places would be wrong), and DJI or other files without a head (done, w28.py). Up to 400 MiB are then read for any file without a head when it is chosen.
- **改法（检查人，参考）**：When the head cannot be read, still look for 'hoov' (with 'mvhd' inside) in the first 400 MB. Its offsets are absolute, so the lost start does not matter; the pictures in the overwritten part are left out and reported.

## 58. A reference that is gone stays chosen after '修另一个'; the repair fails and the only buttons lead into the same failure again.

- **级别**：fails_needlessly（检查人原来写 fails_needlessly），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:1013-1017 (whether it still exists is not asked), 618 and 780 (counts as a disk fault: only '再修一次'); VideoRepairView.swift:469-491
- **会怎样**：Repair a clip of card 1, take the card out, press '修另一个', choose a clip of card 2: step 1 says '参照视频也找好了：DJI_0002.MP4', which is not there any more, although a good reference lies beside the new clip. The repair ends with '参照视频不在原来的地方了 … 重新选它，再修一次。', but there are only '修另一个' and '再修一次', and both lead to the same failure. The way out is only a click on the step dots. Guide: '按钮就是该做的下一步'. The same dead end when the broken video was moved after it had been chosen.
- **多常见**：People who repair clips from several cards or disks one after the other.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/stale broken=$W/media/card1/DJI_0001.MP4 look say=A start end clear "mv=$W/media/card1|$W/media/card1_gone" broken=$W/media/card2/DJI_0101.MP4 look say=S1 step=1 png=stale_step1 start end say=S2 png=stale_result retry start end say=S3 "mv=$W/media/card1_gone|$W/media/card1" -> fails twice. Pictures stale_step1.png, stale_result.png, h_rebuild.png, h_untrunc.png. 1.2.2 offered '换个参照视频再试' after this failure (VideoRepairView.swift:400 there), so the buttons got worse.
- **核对人怎么看**：A step back against 1.2.2, which offered '换个参照视频再试' after every failure. Now a missing reference counts as a disk fault, the only offers are '再修一次' and '修另一个', and both fail the same way. SOP.md:213 says the button is the thing to do next. The way out is only a click on the step dots.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b58.py 58b: the reference of the first clip is gone, then '修另一个' with a good neighbour beside the second clip. Step 1 says '参照视频也找好了' about the missing file (V/png/b58_step1.png), the repair fails twice in the same way (V/png/b58_end.png). V/tools2/gone.py: the same dead end in the new way (DJI) and in the old way (Sony) when the reference goes away after it was chosen.
- **改法（核对人）**：(1) setBroken, after stopSearch(): if let r = reference, fileSize(r) == 0 { forgetReference() }; the search then finds the neighbour. (2) A failure with code ENOENT of the reference itself, while its disk is there, gets the fault .video instead of .disk, in repairExited for both ways (isLostReference in page.diff); then '换个参照视频再试' appears. Keep .disk when the whole disk is gone: there '接好线，再修一次' is right. If the broken video itself was moved, '修另一个' leads to the right place, so nothing is needed. Tried: the second clip is repaired with its neighbour, and both ways offer another reference. Test again: the reference's disk unplugged during a repair.
- **改法（检查人，参考）**：In findReference let the old one 'fit' only while the file exists; after 'not at its place' offer '换个参照视频再试' (reference) or step 1 (broken video).

## 59. If the checking helper dies, a good repaired file is put into the trash with '修出来的文件打不开，里面没有能播放的画面。'

- **级别**：fails_needlessly（检查人原来写 fails_needlessly），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:670-677 (done == nil is treated like 'cannot be opened'); VideoCheckJob at 876 handles the same case rightly ('检查程序意外停下了')
- **会怎样**：A finished 478 MB file went to the trash although nothing was wrong with it; the sentence is untrue, and a long repair has to be done again.
- **多常见**：Rare: the decoder crashes on damaged data, or the system ends the helper for lack of memory.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/f broken=$W/media/pr/IMG_0001.MOV ref=$W/media/pr/IMG_0002.MOV look start phase=checking wait=0.5 kill=framecheck end say=F png=f_killed (kills only the framecheck it started itself); the 478,030,910-byte file is in $W/trash. Same in 1.2.2.
- **核对人怎么看**：done == nil (the checking program died) falls into the branch 'cannot be opened' (VideoRepair.swift:670-677): the finished file goes to the Trash with an untrue reason. VideoCheckJob does it right at line 876. Rare, and the file can be taken back out of the Trash. The same in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b58.py 59: my own framecheck killed during the check -> the good file in the Trash, '修出来的文件打不开，里面没有能播放的画面。'.
- **改法（核对人）**：checkExited, before line 670: if done == nil, missingDisk(of: temp.path) == nil { keepOutput(); fail("修出来的视频已经存好，但检查程序意外停下了（代码 \(status)）。点下面的“只想检查一个视频能不能完整播放”，再检查它。"); return }. With the title of 63 it then reads '修出来了，没检查完'. Tried: the file stays, nothing goes to the Trash. Test again: a result that really cannot be opened must still go to the Trash.
- **改法（检查人，参考）**：done == nil: keepOutput() and say '修出来了，但检查程序意外停下了'.

## 12. The sentence '有 N 小段声音认不出来' appears for recordings without any sound, and also when pictures are lost.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:268 (no sound in the reference still counts as bad sound) and 301 (the next group within reach is taken without noting a break); words: src/Sources/exfat-doctor/main.swift:538, src/Sources/ExFATDoctorApp/VideoRepairView.swift:562, 606
- **会怎样**：For a drone clip that never had sound the program speaks of pieces of sound it could not read. For a small hole that took 1 to 3 pictures it names only a piece of sound and the page says '别的声音都在', so the user does not learn that pictures are missing and that the film jumps there.
- **多常见**：Drone clips (36 of 545 DJI recordings here have no sound) with any damage, and small holes in 720p clips.
- **检查人的证据**：F = <review>/work/find. foreign_real.py 1331 1332 1333 69206016 69206016 150000000 (packaged program): '没有声音 // 有 1 小段声音认不出来'. holes.py with line 2901, reference 2889, holes of 16, 32, 64 and 128 KiB (F/holes.jsonl): in 17 of the 24 holes of 16 to 64 KiB 1 to 3 pictures are gone, but only a piece of sound is named.
- **核对人怎么看**：soundPiece counts badSound even when the recording has no sound track, so a drone clip is told '有 1 小段声音认不出来'. In clips with sound a missing picture between two good ones is named only as a missing piece of sound; the picture itself is not mentioned.
- **核对人的证据**：P = <review>/work/verify_a. Line 1331 (no sound): '修好了：… 没有声音 // 有 1 小段声音认不出来' (P/w21.py). Line 2901, reference 2889, 40 random holes of 16 to 128 KiB (P/w15.py): in 23 a picture is missing and only sound is named. Code: IndexRebuildRun.swift:266-274 and 301.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). In soundPiece: guard let s = g.sound else { return false }. In the loop, when the next group lies within reach: without a sound track anything in between is a break (breaks.append(found.count), skipped = m.at - n.end). With sound, if bytes were left over and the clock went on by more than 1.6 picture times, add a gap with the missing seconds.
Result: all 23 cases named as a gap, no sentence about sound for recordings without any. The command line then prints '约有 0.0 秒' for a single picture; say '不到 0.1 秒' below 0.05.
Test again: genuine cuts (done) and recordings whose picture numbers skip (the clock decides, not the number).
- **改法（检查人，参考）**：In soundPiece: without g.sound do not count badSound, but note a gap. In line 301: when the bytes in between are not used up by sound, or the clock in the next note is more than 1.5 picture times later, add a gap with the pictures that are missing.

## 22. The page says 'a few small pieces have no sound, all other sound is there' although nearly all or all of the sound is missing.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 b：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:734-755 (745, 749) and :785; VideoRepairView.swift:562 and :606
- **会怎样**：The outcome only looks at the number of unread pieces, never at how much sound was found. With 3 % of the sound the title is '修好了，有几小段没声音' and the hint '有 N 小段声音认不出来，别的声音都在。'. When the reference has no sound track at all, report.sound is nil and noSound stays false, so the same words appear for a file without any sound. Another reference, which would help, is not offered (line 785).
- **多常见**：iPhone ProRes with a reference from the other camera app, or a DJI reference without sound such as a time-lapse. Seldom, but the person may delete the original after reading this.
- **检查人的证据**：- Packaged program, 3162 by 3014 cut to 250 MB (out/caseE1.txt; JSON: seconds 2.867, sound 0.0853, badSound 4, lostAtEnd 0, holes 0), framecheck ok.
- Line 1530 cut at 70 % with a soundless copy of 1526 as reference (silentref.py, refs/silent_1526.MP4): '101 帧，1.69 秒，没有声音 / 有 56 小段声音认不出来', sound nil, badSound 56. With the real 1526 the sound is there.
- The reports were produced by running the program; the words on the page follow from the lines named (the window program was not started).
- **核对人怎么看**：VideoRepair 745 calls it 'no sound' only if not one sound frame is there and the REFERENCE has sound (wantsSound, line 1185). A few hundredths of a second of sound, or a reference without sound, give 修好了，有几小段没声音 and 别的声音都在 although nearly all or all of it is missing; and otherReferenceHelps stays false, so the button that would help is not offered.
- **核对人的证据**：Line 3162 by 3014, 250 MB: 0.085 s of sound for 2.867 s of picture, badSound 4. Line 1530 at 70 % with a reference without sound (lib/t22.py): rc 1, 101 pictures, no sound track, badSound 56; with wantsSound false the code gives 有 56 小段声音认不出来，别的声音都在。 I worked the page out from the code (outcome, title 562, hints 606-607), I did not open the window.
- **改法（核对人）**：VideoRepair.swift 745: `let heard = d.streams.contains { $0.type == "audio" && $0.frames > 0 }` and `o.noSound = (wantsSound || r.sound != nil || Double(r.badSound) > s) && (!heard || r.badSound > 0 && (r.sound ?? 0) < s / 2)`. The part `Double(r.badSound) > s` keeps drone clips, which have no sound at all, from being told that their sound is missing because of one damaged place; a plain `r.badSound > 0` would do that. VideoRepairView 562: 画面修好了，声音没认出来; 607: 声音没认出来，或者只认出一点：换个参照视频再试。 + 原视频先别删。 otherReferenceHelps then becomes true through noSound. It compiles in my copy; not seen on screen. Test again: these two cases, a good DJI clip of under 1 s, a Mavic clip (no sound).
- **改法（检查人，参考）**：If r.sound is nil or less than half of r.seconds while badSound > 0, treat it as 'no sound' ('声音大多没认出来：换个参照视频再试，原视频先别删') and let otherReferenceHelps be true.

## 30. After Control-C clip-info goes on and gives false answers for all the remaining videos, with exit code 0 instead of 3.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/exfat-doctor/main.swift:554-580 (the loop never looks at stopFlag; exit is 0 or 2); Sources/ExFATCore/IndexRebuildRun.swift:102-110 (canTry turns "stopped" into false)
- **会怎样**：With --reference, every DJI video after the stop is reported as "用这段参照视频重建不了" / "worksWithReference":false although it does work, and the program ends with code 0 as if it had checked everything. iPhone videos without a reference are reported as "读不出来：已停止。" with code 2. Code 3 (stopped) never comes.
- **多常见**：Anyone who stops a longer clip-info run and then uses the list. Command line only.
- **检查人的证据**：<review>/work/safety/exp/info_stop.py: 320 arguments (8 clips, 40 times), INT after 1 s: code 0, 320 lines, 54 true and 266 false (an earlier run: 69 and 251). exp/info_truth.py: the same 8 clips (2574, 2582, 2588, 2590, 2832, 2835, 2847, 2848; reference 2582) without a stop: 8 of 8 true. exp/info_stop2.py: 200 iPhone arguments, INT after 0.02-0.5 s: code 2, 150-198 times "读不出来：已停止。", although all four clips read fine.
- **核对人怎么看**：After Control-C the loop goes on. canTry turns 'stopped' into false (IndexRebuildRun.swift:102-110), so videos that can be repaired are listed as '重建不了' with exit code 0. SOP.md:334 promises code 3 for a stop. Command line only.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b29.py: 40 DJI clips, Control-C after 0.15 s: 40 answers, 30 of them different from the undisturbed run, exit 0. V/tools2/stop30.py: 1600 iPhone arguments, Control-C after 0.5 s: 1597 times a read error, exit 2.
- **改法（核对人）**：main.swift, in the loop of clip-info, in two places: directly after 'let works = …' and as the first line of the catch block: if stopFlag.isSet { die("已停止。", 3) }. The reviewer's single check before printing misses the catch, which is where iPhone clips end up. Tried: stops at once with code 3, no false answer. Test again: a list without a stop gives the same answers as before.
- **改法（检查人，参考）**：In the loop, before printing a video's answer: if stopFlag.isSet { exit(3) }.

## 31. clip-info with a reference that does not exist or is empty says "用这段参照视频可以重建不了"-style failure ("用这段参照视频重建不了") with exit code 0, instead of saying that the reference cannot be read.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:102-110 (try? turns every error into false); Sources/exfat-doctor/main.swift:557 and 571
- **会怎样**：A misspelled reference path gives the same answer as a reference that does not fit. The person concludes that the video cannot be repaired with it. rebuild-index says "参照视频读不出来：…找不到了（ENOENT）" with code 2 for the same path. By the code, a reference on a disk with read errors gets the same false answer.
- **多常见**：A typing mistake on the command line. The page is hardly affected: it opens the reference before.
- **检查人的证据**：<review>/work/safety/exp/info_stop.py, last two cases: clip-info on clip 2574 with --reference typo.MP4 (missing) and with an empty file: code 0, "… · 用这段参照视频重建不了", nothing on stderr. exp/usage.py, case "reference missing": rebuild-index gives code 2 and the right reason.
- **核对人怎么看**：'try?' in canTry turns a missing reference into 'does not work'. rebuild-index names the real reason for the same path. Command line only; a typing mistake is enough. For a reference that is empty or no video, the sentence is true (rebuild-index refuses it as well).
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b29.py: missing reference -> '用这段参照视频重建不了', exit 0, nothing on stderr; rebuild-index with the same path: '参照视频读不出来 … ENOENT', code 2.
- **改法（核对人）**：main.swift, case "clip-info", before the loop: if let r = reference { do { _ = try ClipLook.of(r) } catch { die("参照视频读不出来：\(error)") } }. (MediaFile is not public, so ClipLook.of is the way.) Tried: missing -> code 2 with the reason; empty file, text file and the good reference as before. Test again: an iPhone reference.
- **改法（检查人，参考）**：In the case "clip-info", open the reference once before the loop (ClipLook.of) and end with code 2 and the reason if that fails or it is empty.

## 32. After every stop the page says "没写好的文件已放进废纸篓", but with the new way there is usually nothing in the Trash.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real；同 [60]
- **在哪**：Sources/ExFATDoctorApp/VideoRepairView.swift:442 (SafeBadges(trashed: true) is fixed; line 450 uses job.trashedTemp)
- **会怎样**：rebuild-index deletes its unfinished file itself when it is stopped, or has not made one yet. The badge still sends the person to the Trash, where there is nothing.
- **多常见**：Most stops of a DJI or iPhone repair. Harmless, but untrue.
- **检查人的证据**：<review>/work/safety/exp/page3.py 40 (log: work/safety/page3.log): 40 stops of the page's job at random moments. 11 came during the frame check (video kept). Of the other 29, 22 had put nothing into the Trash and 7 had. The badge itself is read from the code, as the window program was not started. The same fixed badge was in 1.2.2 (line 378); with untrunc it was wrong in 6 of 11 stops (exp/page_untrunc.py).
- **核对人怎么看**：VideoRepairView.swift:442 always says the unfinished file is in the Trash. rebuild-index removes its own file, and while it is searching there is none. The same fixed badge was in 1.2.2. Harmless, but untrue after almost every stop of a DJI or iPhone repair.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b28.py: stopped while finding and while writing: trashedTemp=false both times, nothing new in the Trash of my harness, nothing left in the folder; the page still shows the badge (V/png/b60_writing.png).
- **改法（核对人）**：VideoRepairView.swift:442: SafeBadges(trashed: job.trashedTemp). trashTemp() runs before finish(.stopped), so the value is right when the page draws. Tried. Test again: stop in the old way while untrunc writes (the badge must then appear).
- **改法（检查人，参考）**：SafeBadges(trashed: job.trashedTemp)

## 40. A lost picture is reported as lost sound ('有 1 小段声音认不出来，别的声音都在').

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:300-301 and :272 (DJI: a damaged small picture is handled as sound), soundRounds returning nil (ProRes, via listen :776-779); text in Sources/ExFATDoctorApp/VideoRepairView.swift:606
- **会怎样**：The user is told that a small piece of sound could not be recognised and the rest is fine. In truth one or several pictures are missing and the sound may be complete, so he looks for the fault in the wrong place and does not learn that the picture jumps.
- **多常见**：Usual for small damage in recordings with small pictures: DJI proxy files (LRF), 1080p ProRes. Not with large pictures.
- **检查人的证据**：W=<review>/work/robust, packaged program.
- Real clip line 3031, $W/scripts/real_two_tracks.py: 10 of 12 cases with one damaged picture say only this.
- DJI (made-up, pictures below 64 KB), $W/scripts/holes_dji.py dji 25: zeros of 4 KB 5 of 25, 32 KB 17 of 25; foreign bytes 512 B 1, 4 KB 5, 32 KB 17 of 25. dji264 with 32 KB of foreign bytes: 19 of 25 (logs $W/logs/holes_dji.log, holes_dji264.log).
- Random damage runs: 407 of 1,012 two-track ProRes cases, 214 of 969 DJI cases.
The author's own damage log shows it on a real DJI LRF clip: two holes made, 8 pictures lost, reported 1 hole and 2 pieces of sound.
- **核对人怎么看**：What lies between two pictures and cannot be read is always counted as bad sound: in ProRes 776-779, in DJI 272 and 300-301 when the place is smaller than `farthest` (64 KB or three pieces of sound). So one lost picture is reported as 有 1 小段声音认不出来，别的声音都在, although the sound is all there and a picture is missing. In DJI clips the following pictures, up to the next key picture, are also slightly wrong, because they build on the lost one.
- **核对人的证据**：ProRes, lib/t36.py, line 3031, pictures 40 and 121: one picture lost, nearly all sound right, that message. DJI with small pictures, real line 2885 by 2887 (lib/t40b.py, t40c.py): all 44 damaged pictures gave rc 1, holes 0, badSound 1; after picture 45 the next 14 decoded pictures differ from the original, after picture 97 the next 22; page 修好了，有几小段没声音. DJI clips with large pictures (lines 1530, 601, 1316, 1206) are told properly as a hole, because the place is larger than `farthest`.
- **改法（核对人）**：Words first (they fit all cases): VideoRepairView 606: 有 N 小处认不出来：少了一两帧画面，或者一小段声音。 and title 562: 修好了，有几小处缺了一点. It compiles in my copy. For ProRes the new listen() under 36 also turns such a place into a told hole (proven on line 3031). For DJI the better change, not built by me: in front of line 300, if a note of g.notes[0] stands at n.end or behind the sound found there (`RecordingProfile.length(r, g.notes[0], at: ..., strict: false) != nil`), a picture was lost: append found.count to breaks and add the bytes to skipped, so that the film goes on at the next key picture as it does for large pictures. Test again: t40b.py on lines 2885 and 1530, t36.py on 3031.
- **改法（检查人，参考）**：When a gap does not fit as sound, compare the picture count before and behind it with the sound, or simply count it as a hole of unknown content. Text for example: '有 N 小处认不出来，可能少了几帧画面或一点声音'.

## 60. After '停止' the page says '没写好的文件已放进废纸篓' although nothing was put there.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real；同 [32]
- **在哪**：Sources/ExFATDoctorApp/VideoRepairView.swift:442 (SafeBadges(trashed: true) is fixed)
- **会怎样**：For DJI and iPhone the helper removes its unfinished file itself, and while it is still searching there is none at all. The person looks in the trash in vain.
- **多常见**：Every stopped repair of a DJI or iPhone video.
- **检查人的证据**：Stopped while searching and while writing: job.trashedTemp=false both times, pictures $W/png/stop_finding.png and stop_writing.png (pagetest3 … start phase=finding stop end png=stop_finding; the same with phase=writing).
- **核对人怎么看**：The same line as 32 (VideoRepairView.swift:442).
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b28.py: stopped while finding and while writing, trashedTemp=false both times (V/png/b60_finding.png, b60_writing.png).
- **改法（核对人）**：SafeBadges(trashed: job.trashedTemp), see 32. Tried.
- **改法（检查人，参考）**：SafeBadges(trashed: job.trashedTemp), as line 450 does.

## 61. The page and the guide promise 'Atomos Ninja 能修好', but most H.265 recordings of these recorders give 1 to 12 pictures.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoVisuals.swift:167 ('实测过的相机'); docs/SOP.md:223, 353, 417
- **会怎样**：Ninja V+ H.265: 14 clips tried, 13 give exactly 1 picture, 1 ends with a helper error. Ninja TX H.265: 12 tried, 4 good, 7 stop after 8-12 pictures, 1 with 2142 errors. One ProRes RAW clip: nothing. The person reads '能修好', then '几乎没修出来 … 换个参照视频再试', and another reference does not help.
- **多常见**：Of this disk's Ninja clips 115 are H.265 (59 V+, 56 TX) and 28 ProRes.
- **检查人的证据**：$W/tools/ninja_many.py, ninja_more.py, ninja_count.py; logs ninja_many.txt, ninja_more.txt. V+ lines 1189, 1190, 1192, 1194, 1200, 2506, 2508, 2510, 2513, 2516, 2517, 2518, 2520, 2530. TX good: 2783, 2784, 3087, 3088; bad: 2776, 2803, 3080, 3099, 3102, 3104, 3111, 3118. With another reference 8 of 8 stay as bad ($W/ninja_ref.txt). 1.2.2 gives the same results and has the same words (compare_old_way.txt).
- **核对人怎么看**：The page and the guide promise '能修好' for these recorders. It holds for their ProRes, not for most of their H.265, and on this disk the H.265 clips are the majority. The person is then sent to look for other references in vain. The same words and results in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/out/b61.txt, neighbours of exactly the same size, rate and codec. Ninja V+ ProRes, lines 495, 501, 502: 49/49, 51/51, 53/53 pictures, good. Ninja V+ H.265, lines 1184, 1187, 1188, 2506-2508: 1 picture of 166 to 270. Ninja TX H.265, lines 2776-2778, 3079-3081: 8 pictures of 172 to 237, all '几乎没修出来'. The reviewer also saw 4 good TX clips, so not 'never'.
- **改法（核对人）**：VideoVisuals.swift:167 becomes two entries: Camera(name: "Atomos Ninja ProRes", result: "能修好", …, tone: .success) and Camera(name: "Atomos Ninja H.265", result: "多半修不出来", icon: "circle.lefthalf.filled", tone: .warning). The same distinction in SOP.md lines 223, 353 and 417. Tried: it builds. Test again: how the row of chips wraps in a narrow window.
- **改法（检查人，参考）**：Words: 'Atomos Ninja（ProRes）能修好；H.265 多半修不出来', on the page and in the guide.

## 62. An ordinary iPhone video without a spare index is called '可以试着修' and then '换个参照视频再试', although the guide says it cannot be repaired.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoVisuals.swift:293; VideoRepair.swift:782-786; against docs/SOP.md:226 ('没录满 10 秒就断掉的没有备用索引，修不出来')
- **会怎样**：The person is sent to look for a reference, gets 1 picture and is told to look for another one, again and again.
- **多常见**：Every ordinary iPhone recording that breaks off within its first 10 seconds or so.
- **检查人的证据**：Lines 3023 (cut to 45 %) and 3029 (60 %) with references 3030, 3018, 3029: 5 of 5 tries give 1 picture of 7.6-8.6 s. $W/bin/pagetest3 dest=$W/out/ip broken=$W/media/iphone_b.MOV look step=1 png=iphone_b_step1 ref=<line 3030> look start end say=I1 png=iphone_b_result. Same in 1.2.2, but there the guide did not rule it out.
- **核对人怎么看**：SOP.md:226 says such a recording cannot be repaired, while the page goes on offering another reference. The same behaviour in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b62.py: 14 of 14 ordinary iPhone clips cut before a spare index give 1 picture, 12 to 27 pictures with errors, or nothing, always with the button '换个参照视频再试'. V/tools/b62b.py: other files that start with the same 20 bytes are repaired completely by the old way (lines 4126, 4212, 4371, 4652: 211 of 211; 4457: 210 of 210; 3126: 46 of 46). V/tools2/probe62.py: the iPhone references I checked have streams tagged 'mebx', the others do not.
- **改法（核对人）**：Not in step 1, as the reviewer proposes: about 1,900 other files in the list start the same way, and the ones I tried are repairable. Ask the chosen reference instead: onlySpareIndexHelps = repairWay == .untrunc && referenceInfo?.streams.contains { $0.tag == "mebx" } == true. Then step 2 warns "iPhone 自带相机录的普通视频，没有备用索引就修不出来。这段里没找到备用索引。" (without the green chip), the failure text says the same and that another reference will not help, and the button disappears. Exact lines in page.diff. Tried: lines 3023 and 3024 get the new words, line 4126 is repaired as before. Test again: a reference from another recording app on an iPhone.
- **改法（检查人，参考）**：File written by Apple, not ProRes, no spare index: say in step 1 that it most likely cannot be repaired, and do not offer another reference afterwards.

## 63. A red '没修出来' stands above '修好的视频已经存好，但逐帧检查没能开始'.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepairView.swift:448; VideoRepair.swift:635-638 and 662-667
- **会怎样**：Title and text contradict each other, and the page offers '换个参照视频再试' although the repaired file is there. The same title stands above '视频修完了，但逐帧检查时读不下去了 …'.
- **多常见**：Rare: the app is replaced or moved during a repair, or the destination disk drops out while checking.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/nocheck broken=$W/media/card2/DJI_0101.MP4 look start "mv=$W/bin/framecheck|$W/bin/framecheck_away" end say=C png=nocheck "mv=$W/bin/framecheck_away|$W/bin/framecheck" -> state=failed, outputExists=true. The second case is from the code (same title). Same in 1.2.2.
- **核对人怎么看**：The title '没修出来' stands above '修好的视频已经存好 …', with a button for another reference although the file is there. Rare. The same in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b63.py 63 (my copy of framecheck made non-executable during the repair): state failed, outputExists=true, red title, button '换个参照视频再试'. The second case (a read error while checking) has the same title in the code; I did not run it.
- **改法（核对人）**：VideoRepairView.swift:448: when job.outputExists, use tone .warning, icon exclamationmark.triangle.fill and title "修出来了，没检查完". otherReferenceHelps: guard reference != nil, outcome != nil || !outputExists. Tried (V/png/fix_b63.png). Test again: a real failure keeps the red title and its buttons; the read error while checking keeps '再修一次'.
- **改法（检查人，参考）**：When outputExists: title '修出来了，没检查完', neutral colour, button '再修一次' or '检查'.

## 64. Stopped during the check, the page calls the file '修好的视频' although it already knows that a third is missing.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepairView.swift:439
- **会怎样**：'检查被停止，修好的视频保留着' for a file that holds 3.9 of 6.0 s; what the repair has already reported as missing is not shown.
- **多常见**：People who do not wait for the check of a long video.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/stopchk broken=$W/media/sony_d.MP4 ref=$W/media/ref/sony_ref.MP4 look start phase=checking stop end say=X png=stop_checking. Same in 1.2.2.
- **核对人怎么看**：'修好的视频保留着' is said without looking at what the repair has already reported as missing. People who do not wait for the check of a long video meet this. The same in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b63.py 64: stopped while checking: only that sentence; the same file not stopped: '只修出一部分', 1.78 s missing in the middle.
- **改法（核对人）**：VideoRepairView.swift:439: title "检查被停止，修出来的视频保留着" and below it the hints about what is missing, from an outcome made without the check's result (uncheckedOutcome in page.diff; it works for both ways, with the length from framecheck's first line). Tried: the DJI clip says '中间约 1.8 秒坏了 …', a Sony clip '后面约 1.3 秒没认出来 …'. Test again: stopped in the first moment, before framecheck has said the length (then no hint).
- **改法（检查人，参考）**：'检查被停止，修出来的视频保留着', and the known missing part as a hint.

## 75. The page and the guide say that Atomos Ninja recordings can be repaired, but H.265 of the Ninja V+ and ProRes RAW give one picture or none.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 a：real
- **在哪**：Sources/ExFATDoctorApp/VideoVisuals.swift:167; docs/SOP.md:223, 353, 417
- **会怎样**：The page lists "Atomos Ninja: 能修好" among the tested cameras. For H.265 of the Ninja V+ untrunc finds exactly 1 picture, even with the undamaged original as the reference. The user reads "几乎没修出来" and is told to try another reference, which can never help. ProRes RAW gives 0 pictures.
- **多常见**：About 59 of the 149 Ninja recordings in the list are H.265 of a V+, 6 are ProRes RAW.
- **检查人的证据**：untrunc from the package, first 60 % (at most 150 MB), W/harness.py and W/sum_u.py, table in W/sum_u.log. H.265 of the V+: 1182, 1184, 1193, 1200, 1201, 2498, 2515, 3273: 8 of 8 give 1 picture of 84 to 890; 1182, 1184, 1200, 2498 and 3273 also with themselves as reference. ProRes RAW 3322: 0 of 30. It does work for ProRes (508, 1197, and 491 with a long enough reference) and for H.265 of the Ninja TX (2777, 2784, 2911, 3081). The author's logs contain one Ninja clip, a 1080p ProRes one. Version 1.2.2 behaves the same.
- **核对人怎么看**：The page (VideoVisuals.swift:167) and the guide (SOP.md:223, 353, 417) say '能修好' for Atomos Ninja without any limit. That is true for its ProRes recordings, but most H.265 recordings give one picture or a few. The sentence is the same in 1.2.2.
- **核对人的证据**：P = <review>/work/verify_a; packaged untrunc on cut copies. Lines 1184, 1193, 1200 and 2515 (Ninja H.265): 1 picture each, also with themselves as reference. 2784 with 2777: 8 of 405. 3081 with 2784: 17 of 327. 2777 with 2784: 314. ProRes 508 with 502: 168 of 168. I did not try ProRes RAW.
- **改法（核对人）**：Words only. VideoVisuals.swift:167: result 'ProRes 能修好'. SOP.md:223: 'Sony、Atomos Ninja（ProRes）等' and at the end '能修好；Ninja 录的 H.265 多半只能修出很少几帧'. SOP.md:353 and 417: 'Atomos Ninja（ProRes）'. The reviewer's 'Ninja V+ 修不了' is a little too strong: it depends on the reference (314 pictures in one case), so '多半修不了' is the honest word. Nothing to test but the width of the chip on the page.
- **改法（检查人，参考）**：Write "Atomos Ninja：ProRes 能修好；H.265 看机型，Ninja V+ 修不了" on the page and in SOP:223, 353 and 417, and do not suggest another reference when untrunc finds one picture of an Atomos H.265 clip.

## 76. The guide says that step 1 shows size and frame rate for iPhone videos; for ordinary iPhone videos it shows neither.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 a：real
- **在哪**：docs/SOP.md:198 and 332; README.md:34; Sources/ExFATDoctorApp/VideoVisuals.swift:295 (badges only if look?.head exists)
- **会怎样**：ClipHead is only made for DJI and ProRes. For the usual H.265 or H.264 iPhone video the page shows just the spare-index badge, and clip-info prints only "里面有备用索引". SOP:332 also promises the model (什么机型) for iPhone clips; for ProRes only "ProRes · 3840×2160 · 24 帧" is printed.
- **多常见**：Every ordinary iPhone video, the most common iPhone case. The repair itself is not affected.
- **检查人的证据**：exfat-doctor clip-info on a copy of 3027 cut to 60 % prints only "里面有备用索引". Of the 12,400 listed files 66 have only a spare index and get no size or rate (W/info_all.jsonl). The page part is read from the code.
- **核对人怎么看**：SOP.md:198 and 332 (and README.md:34) promise size and frame rate for DJI and iPhone videos. For ordinary iPhone videos (H.264/H.265) ClipHead is nil, so clip-info prints only '里面有备用索引' and the page shows only that and the size of the file. The repair itself is not affected.
- **核对人的证据**：P = <review>/work/verify_a, P/w28.py. clip-info on a cut line 3061 prints only '里面有备用索引'. Code: LookBadges (VideoVisuals.swift:288-302) draws size and rate only inside if let h = look?.head; IndexRebuild.swift:305-310 returns a head only for DJI and ProRes.
- **改法（核对人）**：The smallest right change is the words. SOP.md:198: 'DJI 和 iPhone ProRes 的视频，还会写出画面大小和帧率，DJI 的连机型一起写出来；iPhone 的普通视频只写“里面有备用索引”。' The same limit in SOP.md:332 and README.md:34. Reading size and rate from the spare index would be nicer, but it is new code for a badge. Nothing to test.
- **改法（检查人，参考）**：Limit the sentences to DJI and iPhone ProRes, or take size and rate from the spare index, which holds them.

## 77. clip-info says 8 bit for most Pocket 3 recordings although they are 10 bit.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 a：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:338 (field 5 of the note is read as bits per colour) and Sources/exfat-doctor/main.swift:568
- **会怎样**：Field 5 of DJI's note is not the depth of the stream on the Pocket 3 in H.265. clip-info prints "8 位" for clips whose hvcC is Main 10.
- **多常见**：441 of 477 Pocket 3 H.265 clips here. Only seen in clip-info, not on the page.
- **检查人的证据**：W/bits_all.py, W/bits_all.log: of 477 Pocket 3 H.265 clips, all 10 bit by their own index, 441 are called 8 bit and 36 are called 10 bit (for example 15 to 20). Mavic 3 Pro and Action 2 are right.
- **核对人怎么看**：The number in DJI's note is not the depth of the recording for H.265: most Pocket 3 clips say 8 although the stream is Main 10. Only clip-info prints it; the page does not.
- **核对人的证据**：P = <review>/work/verify_a; note against hvcC/avcC for all DJI clips. 441 of 477 Pocket 3 H.265 clips say 8 although the description is Main 10, and 36 say 10. The 21 H.264 clips and 47 others agree. Code: exfat-doctor/main.swift:568, IndexRebuild.swift:338.
- **改法（核对人）**：main.swift:568: if let b = h.bits, h.hevc != true { say.append("\(b) 位") }, and leave 'bits' out of the JSON for H.265 as well. Do not correct the number inside ClipHead from the reference: fit() compares the raw notes of both clips. Nothing else to test; the H.264 rule of id 9 keeps using the number, which is right there.
- **改法（检查人，参考）**：Do not print the bits for H.265, or take them from the reference's hvcC.

## 78. Chapter 7 of the guide sends found pieces of Sony and Atomos recordings to rebuild-index --piece, which cannot read them.

- **级别**：wrong_words（检查人原来写 wrong_words），核对人 a：real
- **在哪**：docs/SOP.md:353
- **会怎样**：The sentence names Sony, Atomos Ninja, DJI and iPhone and then says that a piece from free space is done with rebuild-index --piece. That works for DJI and iPhone ProRes only.
- **多常见**：Only technicians who read chapter 7.
- **检查人的证据**：W/piece_sony.py: pieces of 1531 (Sony), 1200 (Ninja H.265) and 508 (Ninja ProRes), each with a fitting reference: 3 of 3 exit 2, "这种视频不是这样排的，这个办法修不了。", no file. The same with DJI clip 1459 works (pieces of 140 to 170 pictures).
- **核对人怎么看**：SOP.md:353 names Sony, Atomos Ninja, DJI and iPhone and then sends 'a piece out of the free space' to rebuild-index --piece without any limit, but that command only knows DJI and ProRes as iPhones write it. Only technicians read this chapter, and the program refuses with a sentence, so the harm is small.
- **核对人的证据**：P = <review>/work/verify_a. rebuild-index --piece on pieces of line 1531 with reference 1532 (Sony), 1200 (Ninja H.265) and 508 (Ninja ProRes): exit 2. 1331 (DJI): exit 0. 3014 (iPhone ProRes): exit 1 with a usable film.
- **改法（核对人）**：SOP.md:353, second half: '从空闲区捞出来的一段，DJI 和 iPhone ProRes 的可以用命令行的 `rebuild-index --piece`（第 6 节），别的机器的不行。' Nothing to test.
- **改法（检查人，参考）**：Add "（只有 DJI 和 iPhone ProRes）" to the --piece half of the sentence.

## 13. ProRes: a good piece of sound of 0.5 s next to a hole is replaced by silence, and the report does not say so.

- **级别**：minor（检查人原来写 minor），核对人 a：real
- **在哪**：src/Sources/ExFATCore/IndexRebuildRun.swift:556-569 (in a break nothing is looked for, not even the whole piece of sound in front of or behind the hole)
- **会怎样**：The gap between two pictures holds a whole piece of sound and the hole. Because the gap is long, all of it counts as foreign. The sound is laid as silence, badSound stays 0, and the report names only the lost picture time (0.08 s).
- **多常见**：About 1 of 8 holes in 4K ProRes without a spare index.
- **检查人的证据**：F = <review>/work/find. Packaged program: hole_real.py 3170 3175 61865984 524288 230000000: exit 1, only '0.1 秒认不出来'; 2.51 s of the 3.01 s of good sound are in the result, 0.43 s of silence in their place; framecheck 0 errors. 3 of 25 random holes in line 3170 (holes.py, F/holes.jsonl) lose 0.51 s of good sound like this, all with badSound 0.
- **核对人怎么看**：A whole piece of good sound next to a hole is replaced by silence because the gap around it counts as a break. The report names the hole but not the silence. The loss is about half a second, and the page does say that something is damaged there.
- **核对人的证据**：P = <review>/work/verify_a. Line 3170, reference 3175, size 230000000, zeros from 61865984 to 62390272: intact sound of 0.506 s replaced by 0.43 s of silence, badSound 0, page only '中间约 0.1 秒坏了'. Code: lay(), IndexRebuildRun.swift:801-845.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a): in lay(), inside if missing > Int(beat.rate / 50) { … }, add report.badSound += 1. That is the smallest right change; fetching the piece back (the reviewer's second proposal) is more code for half a second and not needed.
Test again: genuine recordings must not get badSound (done: 175 ProRes cuts identical).
- **改法（检查人，参考）**：At least count badSound += 1 when silence is laid for a break. Better: at both ends of the break look for a piece of the usual length that ends with zeros before a 16 KB border.

## 21. The recording date of repaired DJI clips is off by one hour, or by 15 to 16 hours, when the camera's clock ran in another time zone than the Mac.

- **级别**：minor（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:1008-1032 (1012 takes the time in the name first, 1027 reads it in the Mac's present time zone)
- **会怎样**：DJI's file name holds the local time of the camera's clock. It is read as local time of this Mac and written into mvhd, tkhd and mdhd. Footage from a trip, or from a camera without summer time, sorts to the wrong hour or the wrong day. Nothing tells the person that the date is a guess. The file's own date, which would be right, is only used when the name has no time.
- **多常见**：27 % of the DJI clips with a time in the name on this disk. Anyone who travels or whose camera clock does not follow summer time.
- **检查人的证据**：- case.py C 1335 and C2 1205: +15.00 h. I2 1316 by 1315 and I5 1318 by 1317: +15.00 h. I1 2885 by 2887 and I3 2906 by 2904: -1.00 h in mvhd (out/case*.txt).
- datecure.py over all 526 DJI clips with a time in the name: 141 are more than a minute off. That is 90 one hour early, 12 one hour late and all 36 Mavic 3 Pro clips 15 to 16 h late; the other 3 also stay off with the cure below.
- With the file date as the guide to the time zone only 3 of 526 stay off.
- **核对人怎么看**：time(inName:) (1008-1032) reads the 14 digits as time of this Mac's zone, but the camera's clock may be set to another zone or not know summer time. 1.2.2 wrote the date of the reference, so it is no step back. The guide says nothing about the date.
- **核对人的证据**：lib/t21.py over 526 DJI clips with such a name, against the date in their own index: 385 right, 90 one hour early, 12 one hour late, 32 by +15 h, 4 by +16 h, 1 by +7 h, 2 by about a quarter of an hour. The file's own date is index date + length within 10 s for 521 of them. With the rule below only 3 stay wrong (lines 15, 1455, 12339). Real runs (lib/t21b.py): lines 1316 and 1335 +15 h -> 0, 2885 and 2906 -1 h -> 0, 1530 stays right; with a file date of today all as before.
- **改法（核对人）**：IndexRebuildRun 1008-1032: in created() read the file date first (`ended`, only if after 2001) and call `time(inName:ended:lasting: report.seconds)`. In there: `here` = the digits in the Mac's zone, `wall` = the digits as GMT; without `ended` return here; `let left = ended - lasting; if (-60 ..< 3600).contains(left - here) { return Int64(here) }; let hours = ((left - wall + 60) / 3600).rounded(.down); return Int64(abs(hours) <= 14 ? wall + hours * 3600 : here)`. Test again: t21b.py with the original file date and with today's date, and the self-test.
- **改法（检查人，参考）**：Use the file date (end of the recording) to find the zone: the whole number of hours between file date and the time in the name, if plausible. Without a usable file date keep today's rule and say that the date is a guess.

## 23. The focal length of the reference is written into the repaired iPhone ProRes clip.

- **级别**：minor（检查人原来写 minor），核对人 b：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:518 (default: kids.append(k) also copies the track's 'meta' of the reference)
- **会怎样**：Place, date and camera notes of the reference are deliberately left out at the movie level, but the notes of the picture track (lens model, 35 mm focal length, f-number) are taken over. The repaired clip then claims a lens it was not shot with.
- **多常见**：iPhone ProRes cut before its first spare index, whenever the neighbouring clip was shot with another lens or zoom.
- **检查人的证据**：- case.py E6_fcc_borders 3166 3167 300 (out/caseE6.txt): camera.focal_length.35mm_equivalent 215 becomes 108.
- lens.py: 25/24 mm, 215, 108, 136 and 190 mm occur side by side among the 24 iPhone ProRes clips. For 3167 the program itself would choose 3166 (autoref.py), so 215 instead of 108.
- **核对人怎么看**：The track-level 'meta' of the reference (lens, focal length) goes into the new file through `default: kids.append(k)` (MovieIndex 518), while the movie-level notes of a reference are left out on purpose (463).
- **核对人的证据**：lib/t23.py, line 3166 by 3167, 300 MB: the new file says 108 mm (35 mm equivalent), the original 215 mm; page 修好了. With the change the new file has no such note. 46 DJI clips looked at: no track of theirs has 'meta' or 'udta', so nothing is lost there.
- **改法（核对人）**：MovieIndex.swift: give trak(...) a parameter `notes: Bool`, pass `notes: notes` from line 461, and in its switch before `default`: `case "meta", "udta": if notes { kids.append(k) }`. With the recording's own spare index (notes true) all stays. Test again: t23.py by reference and by own index.
- **改法（检查人，参考）**：When notes is false, also leave out the 'meta' of the tracks.

## 24. The start timecode of Final Cut Camera clips, and without a spare index also place and camera notes, are gone without a word.

- **级别**：minor（检查人原来写 minor），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:219 (tracks without samples are left out) and :847-913 (only picture and sound are written); MovieIndex.swift:463
- **会怎样**：The timecode track has its single value at the very end of the recording, so it cannot be found again and the track is dropped. Without a spare index the place, model and creation notes are missing as well. The result and the guide say only that picture and sound are back. Somebody who syncs several cameras by timecode finds out in the edit.
- **多常见**：Nearly every Final Cut Camera clip that is repaired.
- **检查人的证据**：- case.py E5_fcc_own 3167 own (out/caseE5.txt): 'TRACK of the original missing in the repaired: tmcd', exit 0, '修好了'.
- The same in caseE6, caseE9 and caseE10; there moov/meta is missing too.
- 17 of the 19 Final Cut Camera clips in the list have such a track.
- **核对人怎么看**：The start timecode (track 'tmcd') of Final Cut Camera clips is not written, with or without a spare index; by reference the place, camera and software notes are gone too (rightly not taken from the reference). Nobody is told, and the guide does not say it.
- **核对人的证据**：lib/t23.py. Line 3167 by its own index at 70 %: picture and sound only, tmcd missing, page 修好了. Line 3166 by 3167: no movie notes at all. For DJI the timecode is right (line 1530: 44155 in both).
- **改法（核对人）**：Words only. Guide 4.7, under the table: Final Cut Camera 拍的视频，修好后没有起始时间码；没有备用索引的，拍摄地点、镜头这些信息也没有。 A line under the result is worth it only for ProRes. Writing the timecode is not the small change: in a cut file its value is not there by reference, and the program would have to invent it. Nothing to test again.
- **改法（检查人，参考）**：One line under the result and in guide 4.7: '起始时间码在文件末尾，找不回来'; without a spare index also '拍摄地点等记录没有了'.

## 25. The spatial sound track of new iPhones keeps its marks for jumping only for the first ten seconds.

- **级别**：minor（检查人原来写 minor），核对人 b：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:365 and :389 (if !sound { mark(...) })
- **会怎样**：The second sound track (apac) has a list of samples where decoding may start. Those of 'hoov' are kept, those of the fragments are ignored because it is a sound track. A jump in this track has to decode everything from the last mark in the first ten seconds on.
- **多常见**：iPhones that record spatial sound (1 clip in the list), longer than ten seconds, and only in programs that use this track. Apple's player on this Mac plays the ordinary stereo track.
- **检查人的证据**：- case.py E7_spatial 12395 own (cut at 70 %): 32 marks in the original's part, 7 in the repaired file.
- seek4.swift, jump to 47 s in that track: 6.6 to 16 s (busy disk) against 0.1 to 0.9 s in the original.
- With 'if !sound || keys != nil' in copy/ (cases/E7_spatial/cured.MOV): 32 marks and 0.1 s. The decoded sound itself is identical.
- **核对人怎么看**：`if !sound { mark(...) }` (MovieIndex 365, 389) also skips the key marks of the spatial sound track (apac), which needs them, so only those of the first spare index (10 s) remain. I could not find any harm: the claimed jumps of 6.6 to 16 s did not repeat.
- **核对人的证据**：lib/t25.py, line 12395 at 70 %: 7 marks in the repaired 50 s where the original has 32. AVAssetReader starting at 47 s: 0.133 s against 0.106 s; with the reviewer's own seek program 0.22 against 0.14 s. The sound after a jump differs from the whole decode in the original as well. With the change: 32 marks and the 'prol' group as in the original.
- **改法（核对人）**：Both lines: `if !sound || keys != nil { mark(...) }`; the 'prol' group comes with the change under 14. Test again: t14d.py on line 12395 at 70 %; AAC tracks must not get an 'stss' (they have none here, keys stays nil).
- **改法（检查人，参考）**：if !sound || keys != nil { mark(...) } in both places.

## 28. If the temporary name gets taken while pictures are still being looked for, the page moves that file, which it did not make, into the Trash.

- **级别**：minor（检查人原来写 data_risk），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:488 (name picked at the start), 558, 561 and 697 (trashTemp without knowing whose file it is); the file itself is only made after the whole search (IndexRebuildRun.swift:949)
- **会怎样**：The page picks "X_修复中（没写完）.MP4" when it starts; rebuild-index creates it only after the search, minutes later for a large video. If a file with that name has appeared meanwhile, rebuild-index rightly refuses (EEXIST), but the page then moves the foreign file to the Trash and shows "没写好的文件已放进废纸篓". A stop or quit during the search takes the same path in the code.
- **多常见**：Very rare: in practice a second copy of the app (another version) repairing the same video into the same folder. The file can be taken back out of the Trash.
- **检查人的证据**：<review>/work/safety/exp/page.py, case "the name is taken by somebody else's file while pictures are being found": the page's real VideoRepairJob (only trashItem replaced by a rename into my folder) reported the foreign file as trashed, trashedTemp true. The stop and quit paths are from the code only.
- **核对人怎么看**：True in the code and in the experiment, but harmless in practice. Somebody else has to make a file called '…_修复中（没写完）' in the same folder during the search. It goes to the Trash and can be taken back; no recording is touched. So I do not call it a data risk.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b28.py: a 20-byte foreign file made under that name while the program was finding pictures -> page '写不进去 … EEXIST', and the foreign file was moved by trashTemp (VideoRepair.swift:561; in my harness into V/trash). The quit path I know from the code only.
- **改法（核对人）**：VideoRepair.swift:561: if trouble?.code != EEXIST { trashTemp() }. The reviewer's rule (only after a progress line 'writing') could leave real half files lying: these lines are limited to one per 0.25 s (tick, IndexRebuildRun.swift:173-180), so a helper that dies just after making its file may not have sent one. Tried: the foreign file stays, trashedTemp=false. Test again: a helper killed while writing must still have its half file moved to the Trash.
- **改法（检查人，参考）**：Call trashTemp() in the rebuild way only after a progress line with phase "writing" has arrived (the program sends it only once its own file exists).

## 29. clip-info cannot be stopped while a read hangs: Control-C, TERM and closing the terminal have no effect.

- **级别**：minor（检查人原来写 crash_or_hang），核对人 c：real
- **在哪**：Sources/exfat-doctor/main.swift:551-580 (no endSoonAfterStop, unlike rebuild-index at line 522); the signals are ignored globally at 128-137
- **会怎样**：On a disk that no longer answers, clip-info stays for as long as the read hangs. INT, TERM and HUP only set a flag that nobody looks at, so only kill -9 ends it. rebuild-index in the same situation ends 15 s after the stop.
- **多常见**：Rare: a technician on the command line with a dying disk. The page does not call clip-info.
- **检查人的证据**：<review>/work/safety/exp/info_stop.py (log: work/safety/info_stop.log): on a FIFO, as a stand-in for a read that never returns, clip-info was still there 25 s after INT, TERM and HUP; rebuild-index on the same FIFO ended 15.0 s after TERM with code 3.
- **核对人怎么看**：Only for technicians on the command line with a disk that no longer answers; the page never calls clip-info. rebuild-index has the guard (main.swift:522), clip-info (551-580) has not.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b29.py (a read that hangs, through my library V/bin/fault.dylib): clip-info still ran 25 s after Control-C; rebuild-index ended after 15.4 s with code 3.
- **改法（核对人）**：main.swift, case "clip-info", before the loop: endSoonAfterStop { }. Tried: ends 15.0 s after Control-C with code 3. Test again: an ordinary clip-info run over a list.
- **改法（检查人，参考）**：Add endSoonAfterStop { } at the start of the case "clip-info".

## 33. rebuild-index writes under the final name from the start, so a forced end leaves a half file called OUT, in text mode without a word, and the next run is refused because of it.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/exfat-doctor/main.swift:522 with 151-158 (after 15 s only a JSON line, then _exit(3)); Sources/ExFATCore/IndexRebuildRun.swift:949 (final name), 978-984 (result of unlink not looked at)
- **会怎样**：If a write or the final fsync takes longer than 15 s after a stop (slow or dying disk), the program ends with code 3 and leaves the half or even the whole file under the name the person gave. With --progress-json it says only "已停止。", in text mode nothing at all. The same command again ends with "那里已经有同名的东西了（EEXIST）". The same file is left by kill -9, and when unlink fails because the disk is gone; that is not told either. The page is not affected: it uses a temporary name and moves the file to the Trash.
- **多常见**：Rare: command line only, with a very slow or failing disk, kill -9 or a power cut.
- **检查人的证据**：<review>/work/safety/exp/hangs2.py (my build of the unchanged snapshot, pwrite or fsync slowed to 40 s by work/safety/bin/fault.dylib): hanging write: code 3, 15.2 s after TERM, 16,777,216 bytes left at OUT; hanging fsync: code 3, all 21,196,840 bytes left; text mode prints nothing; same command again: code 2, EEXIST. exp/stops.py: 8 of 30 kill -9 leave a part file. exp/faults.py, case "cannot be removed": 5,000,000 bytes stay and are not mentioned. exp/page2.py: the page trashes it.
- **核对人怎么看**：Only on the command line and only when a write hangs longer than 15 s after the stop. The page uses its own temporary name. Nothing existing is lost, but a half file stays under the final name without a word.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b34.py (hanging write through V/bin/fault2.dylib): ended 15.0 s after Control-C with code 3. The last words in text mode are the progress line, 16,777,216 bytes are left under the final name, and the same command again ends with EEXIST, code 2.
- **改法（核对人）**：main.swift:522: remember whether the output existed before, and in the forced end print in text mode "已停止。没写完的文件留在 …，可以删掉。" (exact lines in V/out/patches/core.diff). The reviewer's way has two risks. RENAME_EXCL gives ENOTSUP on file systems that do not support it (man renamex_np; I could not try exFAT, FAT or network disks), so it would need a fallback. Removing the file inside the forced end can hang on the same disk, and then the program never ends. Tried: the sentence appears with the path. Test again: an ordinary stop (file removed, no such sentence).
- **改法（检查人，参考）**：Write to a temporary name next to OUT and rename it with RENAME_EXCL once fsync and close have succeeded; in the forced end, remove that file and print "已停止。" in text mode too.

## 34. That OUT already exists, or that its folder is missing, is only told after the whole broken video has been searched.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:949 (open with O_EXCL comes after make()); nothing checks it earlier in Sources/exfat-doctor/main.swift:519-528
- **会怎样**：With a large recording the person waits minutes and then reads "新文件建不了：找不到了（ENOENT）" or "…已经有同名的东西了（EEXIST）", which could have been said at once. Nothing is overwritten.
- **多常见**：Every command-line run with a wrong or used name. The page picks a free name and checks the folder before it starts.
- **检查人的证据**：<review>/work/safety/exp/late.py (log: work/safety/late.log): 4.34 GB recording, folder of OUT missing: code 2 after 441 s (the disk was busy with other jobs; about 1 s of it was processor time). OUT already there: still not told after 600 s, when my script ended the run. With a 60 MB recording it comes within seconds.
- **核对人怎么看**：The output is opened only after the whole search (IndexRebuildRun.swift:949). Command line only: the page picks a free name and checks the folder first. Nothing is overwritten.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b34.py with reads slowed by 20 ms on a 48 MB clip: 'name taken' told after 4.6 s, 'no such folder' after 2.6 s. With gigabytes that becomes minutes; I did not repeat the reviewer's 441 s run. The file that was there stayed untouched.
- **改法（核对人）**：At the start of run(): var there = stat(); if lstat(outPath, &there) == 0, throw RebuildError(.write, "新文件建不了：\(errorText(EEXIST))。", code: EEXIST, path: outPath). Then access(folder, W_OK) on the parent folder, with the same kind of error from errno. Keep O_EXCL at 949. canTry does not call run(), so it is not affected. Tried: both told after 0.0 s. Test again: output in the current folder (empty parent name), and the self-test.
- **改法（检查人，参考）**：Before the search, check that OUT does not exist and that its folder is there and writable; keep O_EXCL for the real creation.

## 35. On the command line up to half a second lost at the start or end is not mentioned and gives exit code 0, although the JSON line and the page report it.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/exfat-doctor/main.swift:535, 537 and 540 (threshold 0.5 s); the page uses 0.2 s (Sources/ExFATDoctorApp/VideoRepair.swift:736-737)
- **会怎样**：The guide says only 0 means "都好了" and that 1 means a part could not be found again. With 26 unrecognised pictures at the end, the text says only "修好了" and the code is 0. The JSON line says lostAtEnd 0.43, and by the code the page adds "最后约…没认出来。原视频先别删。" The library already sets losses of up to 2.5 pictures to 0, so the second threshold only hides real ones.
- **多常见**：Whenever the last moments before the cut are damaged or not recognised; at most 29 pictures at 59.94 per second.
- **检查人的证据**：<review>/work/safety/exp/small_loss.py (clip 2590, reference 2582): last 0.45 s replaced by random bytes: 370 of 396 pictures, JSON lostAtEnd 0.43, exit 0, text without a word about it. Last 0.60 s: 361 pictures, exit 1, "结尾约 0.6 秒没能找回".
- **核对人怎么看**：The command line keeps quiet below 0.5 s, the page reports from 0.2 s, and SOP.md:334 says only 0 means all is well. People on the page are told; only command-line users are not.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b35b.py (line 2588, last part replaced by random bytes): 0.25 s -> lostAtEnd 0.25, exit 0, no word; 0.40 s -> 0.39, exit 0, no word; 0.60 s -> exit 1. V/tools/b35.py, 84 plain cuts: 2 of them (lines 1334 and 1459) give lostAtEnd 0.055 and 0.067 although every whole picture was found.
- **改法（核对人）**：main.swift:535, 537 and 540: 0.5 -> 0.2, the page's limit. The reviewer's 'whenever above 0' would call such plain cuts a loss (2 of 84 in my run). Tried: 0.25 s and 0.40 s -> exit 1 with the line; 0.14 s -> exit 0. Test again: plain cuts stay at exit 0 (84 of 84).
- **改法（检查人，参考）**：Print the line and exit with 1 whenever lostAtStart or lostAtEnd is above 0.

## 41. When the rest of a DJI recording is empty (zeros or 0xFF), the progress stands still for up to minutes and Stop takes 15 seconds.

- **级别**：minor（检查人原来写 crash_or_hang），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:120-134 (WindowReader.find of one byte has no tick), called from nextGroup, IndexRebuildRun.swift:458-470
- **会怎样**：The search for the first tag byte runs through the whole empty rest in one call. Nothing is reported and the stop flag is not looked at. Only the emergency exit in main.swift ends the process after 15 s. To the user it looks hung.
- **多常见**：Realistic. A camera reserves room before it fills it (the code comment says so), and broken-off copies end in zeros. On a fast disk it is a few seconds, on a slow or busy disk (the app paces exFAT disks) minutes.
- **检查人的证据**：W=<review>/work/robust. $W/scripts/perf2.py and fakes_big.sh, log $W/logs/fakes_big.log, on the shared hard disk: 2 GB of zeros 232.7 s without a sign, 2 GB of 0xFF 268.9 s, 1 GB 36.7 and 34.7 s (CPU only 0.23 s per GB, so it is all disk time). With noise instead the longest silence is at most 1.7 s. $W/scripts/perf.py ... dji_zero ... stopafter 2: ended 15.09 s after the stop request; with noise 0.27 s.
- **核对人怎么看**：find() (IndexRebuild 120-134) runs through an empty rest without a tick, because nextGroup (458-470) ticks only every 4096 hits. But it is only the time the disk needs to read that rest, and it ends by itself.
- **核对人的证据**：lib/t41.py, line 1316 by 1315, 60 MB + empty rest. 1 GB from a hard disk that was busy with other work: 6.3 s without a message, 0.13 s of processor time; from memory 0.6 s for 1 GB, 1.1 s for 3 GB. So one to several minutes for tens of GB, and Stop waits for at most 15 s meanwhile.
- **改法（核对人）**：IndexRebuild.swift: `func find(_ v: UInt8, _ from: UInt64, _ to: UInt64, each: (UInt64) throws -> Void = { _ in }) throws -> UInt64?` with `try each(p)` as the first line of its loop; in nextGroup: `try r.find(g.notes[0].tag, p, to, each: { try tick(.finding, at: $0) })`. Tested: Stop then works in 0.0 s in the worst made file, the processor time stays the same. Test again: t41.py with stop, the self-test.
- **改法（检查人，参考）**：Give this `find` the same `each:` callback as the other one and call tick once per window.

## 42. With --piece --start N, where N is no multiple of 16 KB, the second sound track is wrong everywhere and the program says 修好了.

- **级别**：minor（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:750 (addSound) and :793 (end(of:)): they round up to absolute multiples of the border, while scanBorders counts borders from options.start (`zero`, :541)
- **会怎样**：Pictures and the first sound track are right. The second track's pieces are looked for at the wrong addresses and consist of other bytes from start to end.
- **多常见**：Command line only (the window program never sets --start), and only recordings with two sound tracks, as the newer iPhones write them.
- **检查人的证据**：/usr/bin/python3 -I -B <review>/work/robust/scripts/startpiece.py with the packaged program: start 0 and 16384: both tracks 2.51 s right. Start 512, 1000, 4096: track 2 has 0.00 s right and 2.51 s wrong, rc 0.
- **核对人怎么看**：scanBorders counts the borders of a piece from its own start (541), but addSound (750) and end(of:) (793) round to multiples from 0, so the second track of every round is read from the wrong place. Only with `rebuild-index --piece --start N` where N is no multiple of 16 KB, that is only in the command-line program.
- **核对人的证据**：lib/t42.py with a made two-track clip: start 512, 5000 and 20000 give a second track that is entirely wrong, rc 0; start 0 and 16384 are right. With the change all five are right.
- **改法（核对人）**：One function for all three places: `private func border(_ p: UInt64, _ b: RecordingProfile.Borders) -> UInt64 { let zero = place == nil ? options.start % b.step : 0; return (max(p, zero) - zero + b.step - 1) / b.step * b.step + zero }`; scanBorders `func up(_ p: UInt64) -> UInt64 { border(p, b) }`; addSound `p = border(p + UInt64(r.moments * s.bytes), b)`; end(of:) `p = border(p + UInt64(r.sound.moments * s.bytes), b)`. Test again: t42.py, reg.py, split.py.
- **改法（检查人，参考）**：Subtract `zero` before rounding and add it again, as `up` in scanBorders does.

## 44. A spare index that notes one common size for all pictures crashes the program as soon as pictures follow behind it.

- **级别**：minor（检查人原来写 crash_or_hang），核对人 b：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:140 (range first ..< min(sizes.count, first + count) with upper < lower); cause :154-159, add(at:size:lasting:) appends to `sizes` without first turning constantSize into a list, as add(run:) does
- **会怎样**：After the first added picture the list has 1 entry while the table counts many. The next walk over the chunks builds an impossible range: Swift trap, no file.
- **多常见**：Very rare: all pictures up to the spare index must have exactly the same size (a still, synthetic picture). All 24 real iPhone-type ProRes clips have varying sizes.
- **检查人的证据**：W=<review>/work/robust. $W/scripts/hostile.py, then packaged: exfat-doctor rebuild-index $W/out/const.MOV OUT: rc 133. Control const_control.MOV (sizes as a list): rc 0, 80 pictures. Apple's writer does note a common size when all pictures are equal (my still recording: stsz 141072 x 300).
- **核对人怎么看**：If all pictures in a spare index have one common size (constantSize), add(at:size:lasting:) (154-159) appends to `sizes` without writing out the sizes so far; `sizes` is then shorter than `count` and a later index traps. ProRes pictures of a camera never all have the same size, so this is a made case, and only the helper program ends.
- **核对人的证据**：lib/t44.py: a made clip with one size for all, followed by pictures behind the spare index: rc -5; the same clip with a list of sizes: fine. With the change 80 pictures, rc 0, with and without a reference.
- **改法（核对人）**：First lines of add(at:size:lasting:): `if constantSize > 0 { sizes = [UInt32](repeating: UInt32(clamping: frameBytes), count: count); constantSize = 0; frameBytes = 0 }`. Test again: t44.py.
- **改法（检查人，参考）**：In add(at:size:lasting:): if constantSize > 0, fill `sizes` with it `count` times and set it to 0 first.

## 45. An edit list near 2^63 in the spare index crashes the program.

- **级别**：minor（检查人原来写 crash_or_hang），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:223 (`n.mediaTime += ...`); the value comes unchecked from MovieIndex.swift:270-271 (64-bit 'elst')
- **会怎样**：If a track's edit list starts at media time 2^63-1 and the picture starts later than that track, the sum overflows: Swift trap, no file. `lead` is limited to 2^40, mediaTime is not.
- **多常见**：Made files only.
- **检查人的证据**：W=<review>/work/robust. /usr/bin/python3 -I -B $W/scripts/edits.py, then packaged: exfat-doctor rebuild-index $W/out/edits_max.MOV OUT --reference $W/data/made/one_track_ref.MOV: rc 133. Control edits_control.MOV (2883): rc 0, 150 pictures. The crash report of my own build of the source names IndexRebuildRun.swift:223, arithmetic overflow.
- **核对人怎么看**：The start in an edit list of version 1 is taken as it is (MovieIndex 270-271); near 2^63 the addition in IndexRebuildRun 223 overflows and traps. Made files only, and only the helper program ends.
- **核对人的证据**：lib/t45.py with the reviewer's edits_max.MOV and its control: rc -5 against rc 0; with the change both rc 0.
- **改法（核对人）**：MovieIndex.swift 271: `if t >= 0 { mediaTime = min(t, 1 << 40); break }` (the line above already limits `lead` in the same way). Test again: t45.py.
- **改法（检查人，参考）**：Cut mediaTime when reading it: `mediaTime = min(t, 1 << 40)`.

## 46. An address just below 2^64 in a fragment of the spare index passes the check, and the new file with that address is called 修好了.

- **级别**：minor（检查人原来写 bad_result_called_good），核对人 b：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:149 (`c.offset &+ n` wraps to a small number), so the limit check in IndexRebuildRun.swift:1161-1163 (inside) and end(of:) accept it
- **会怎样**：The end of the picture wraps to about 4000 and counts as 'inside the file'. The new index names a picture at 18446744073709550616. rc 0, '修好了：16 帧'.
- **多常见**：Made files only.
- **检查人的证据**：W=<review>/work/robust. $W/scripts/hostile.py, then packaged: exfat-doctor rebuild-index $W/out/wrap.MOV OUT: rc 0. framecheck OUT afterwards reports errors, so the page would not call it good; the command line does.
- **核对人怎么看**：`c.offset &+ n` in `place` (MovieIndex 149) wraps round, so a chunk just below 2^64 ends at a small number and passes the test that everything lies inside the file (1161-1163). The new index then points into nothing. It needs an address just below 2^64 in a fragment, and the window program does not call it good: framecheck finds errors.
- **核对人的证据**：lib/t45.py with the reviewer's wrap.MOV: packaged rc 0, 16 pictures, one chunk at 2^64 - 1000; framecheck reports 3 errors, so the page says 修出来了，但有错误, not 修好了 as the finding says. With the change 15 pictures, all inside the file, no error.
- **改法（核对人）**：In `place`: `let (e, over) = c.offset.addingReportingOverflow(n); r = (min(r?.0 ?? .max, c.offset), over ? .max : max(r?.1 ?? 0, e))`. Test again: wrap.MOV and one clip with its own index.
- **改法（检查人，参考）**：Use addingReportingOverflow in `place` and treat an overflow as 'outside the file'.

## 47. Small made files can cost minutes of computing or gigabytes of memory, without progress and with Stop needing 15 seconds.

- **级别**：minor（检查人原来写 minor），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:478-508 (picture(): no limit for the number of parts or the total length, no tick), :720-737 (two-track search for the first sound, no tick); MovieIndex.swift:349-397 (add(run:): up to 2^24 pictures per run without any byte behind them)
- **会怎样**：A chain of tiny picture parts makes the search quadratic. A two-track gap without a fitting length costs seconds per gap. Runs of pictures with size 0 allocate 320 MB per 16 bytes of file.
- **多常见**：Made files only; no real clip or random damage came near it.
- **检查人的证据**：W=<review>/work/robust, packaged program.
- $W/scripts/chain.py: 1/2/4/8 MB take 0.16/0.64/2.56/10.18 s CPU.
- $W/scripts/fakepro.py two_gaps: 4 MB 8.23 s, 6 MB 12.30 s CPU.
- $W/scripts/moofs.py bomb N: 4/8/16 runs take 1288/2568/5129 MB of memory.
- $W/scripts/stops.sh: Stop needs 15.06 s in the chain and 15.17 s in the two-track gaps, but 0.00-0.38 s in the other loops tried there.
- **核对人怎么看**：picture() (478-508) follows a chain of parts through the rest of the file for every group, so the time grows with the square of the file size, without a tick; and a fragment may claim 2^24 - 1 pictures per run without any bytes behind them, which takes 5 GB of memory. I reproduced it only with files made for it; no real recording here behaves like that.
- **核对人的证据**：lib/t47.py with files from the reviewer's chain.py and moofs.py. A chain file of 5.9 MB: 2.7 s without a message; one of 10.1 MB: 10.5 s, Stop took 9.1 s. 'bomb 16', a file of 0.1 MB: 3.8 s and 5,129 MB of memory. With the tick from 41: Stop 0.0 s, longest silence 0.4 s, the same total time. I did not run the 'two_gaps' file or try lines 720-737.
- **改法（核对人）**：The change under 41 is enough for progress and Stop. Against the memory: in add(fragment:) hand the file size down and refuse a run when `count + n` is larger than the file has bytes (every sample needs at least one), next to the existing limit at 362. A size limit for pictures is not needed for real recordings and could hit large ones. Only the tick is built and tested.
- **改法（检查人，参考）**：Stop a picture at the largest size the reference allows (for example 3 x its largest), call tick in both loops, and refuse runs whose pictures have no bytes.

## 48. rebuild-index reads only the first 'mdat': of a recording interrupted while Apple's writer was working it saves the first part and says 修好了.

- **级别**：minor（检查人原来写 minor），核对人 b：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:168-182 (DataPlace takes the first 'mdat'); lostAtEnd in IndexRebuildRun.swift:87-91 is measured only to the end of that box
- **会怎样**：A recorder that uses Apple's movie fragments leaves 'moov', then 'mdat' and 'moof' in turn. The command writes a file from the first 'mdat' only, rc 0, lostAtEnd 0, although 17 MB of pictures lie behind it. The page does not lead there, because it correctly says such a file opens and needs no repair.
- **多常见**：Command line only, and only if somebody repairs a file that already opens.
- **检查人的证据**：W=<review>/work/robust. Packaged: exfat-doctor rebuild-index $W/real/unfinished_prores.mov OUT --reference $W/real/finished_prores.mov (an AVAssetWriter recording whose process was killed): rc 0, 300 pictures, 10.00 s, bytesUsed 85,700,608 of 102,858,752.
- **核对人怎么看**：DataPlace takes the first 'mdat' only (IndexRebuild 168-182), and lostAtEnd is counted up to the end of that box (87-91), so in a file with several 'mdat' the rest is neither repaired nor mentioned. As far as the finding and I know only the command-line program gets there: the unfinished file can be opened, and the window says so and offers no repair.
- **核对人的证据**：lib/t48.py with the reviewer's unfinished ProRes file: rc 0, 300 pictures, 10.0 s, 85.7 of 102.9 MB used, nothing said. The unfinished file itself opens and plays the same 300 pictures.
- **改法（核对人）**：Smallest honest change: while DataPlace walks the boxes, remember whether another 'mdat' follows the chosen one, and let run() add those bytes to the loss at the end (`dataEnd - draft.end` plus their sizes, times perByte), so that rc becomes 1 and the rest is named. Not built by me. Test again: this file, and normal recordings (one 'mdat': no change).
- **改法（检查人，参考）**：If another 'mdat' or 'moof' follows behind the first 'mdat', say so (or count the rest as lost), or refuse with the hint that the file already has an index.

## 55. The direction of the picture (upright or turned) is copied from the reference, so a good repair can lie on its side and nobody says why.

- **级别**：minor（检查人原来写 bad_result_called_good），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:284-296 (direction is not compared) and MovieIndex.swift:493-494 (track header copied); Sources/ExFATDoctorApp/VideoRepair.swift:732-754 (no hint); docs/SOP.md 4.7 (silent about it)
- **会怎样**：A clip filmed upright (matrix 0,-1,1,0) comes out lying on its side (1,0,0,1) with '修好了，逐帧检查没有错误'. The person thinks the repair damaged it.
- **多常见**：6 of 545 DJI clips here; more for people who turn the camera between clips (action cameras: 9 of 10 clips of one setting are stored turned by 180 degrees, one is not).
- **检查人的证据**：Line 11026 cut to 40 % with its real neighbour line 11025, chosen by the page: $W/bin/pagetest3 dest=$W/out/turn broken=$W/media/turn/DJI_0004.MP4 look start end say=T png=turn_result -> good, 886 frames. $W/tools/simulate_auto.py over all 545 DJI clips where they lie: 10 find no reference, 6 get one of another direction (lines 2609, 2610, 11026-11029).
- **核对人怎么看**：True, and the guide says nothing about it. But only the display flag is wrong: picture, sound and timing are complete, and any editor turns it in one step. A filmmaker sees it at once, so I do not count it as a bad result.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b55.py: line 2609 (turned by 180 degrees) with its neighbour 2608 comes out upside down; line 11026 (90 degrees) with 11025 lies on its side; page good, not a word (V/png/b55_2609_side.png, b55_11026_side.png). V/tools/sim.py: 6 of 558 automatic pairs differ (lines 2609, 2610, 11026-11029).
- **改法（核对人）**：One sentence in SOP.md at line 203: "画面的方向照参照视频写：放出来横了或倒了，在剪辑软件里转一下，或者换一段同样拿法拍的参照视频。" No hint under every good result: it would worry 99 of 100 people for nothing. Nothing to test again.
- **改法（检查人，参考）**：A hint under the result and a sentence in the guide: '画面方向照参照视频。放出来是歪的或倒的，换一段同样拿法拍的当参照。'

## 65. '换一种修法再试' does nothing visible when the folder cannot take the file any more; the page only flips to '没修出来' without a reason.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:1203-1207 (changes 'way' before it is sure that it can start), 1178 (silent return)
- **会怎样**：No job is started, but '这种修法没认出画面，另一种认得出来' has become '没修出来 … 换个参照视频再试'. The reason (folder not writable, disk too full) is not shown.
- **多常见**：Rare: the folder became full or read-only between the two tries.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/ow2 broken=$W/media/ow/DJI_0001.MP4 ref=$W/media/ow/DJI_0002.MP4 look start end wait=3 say=O1 png=o1 "chmod=$W/out/ow2|555" other wait=1 say=O2 png=o2 "chmod=$W/out/ow2|755"
- **核对人怎么看**：retryTheOtherWay changes 'way' and startRepair returns silently when the folder cannot take the file. The old failed job stays with another title and without its button. Rare.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b63.py 65: folder made read-only between the two tries: no job starts, the heading turns into '没修出来 … 换个参照视频再试', no reason shown (V/png/b65_after.png).
- **改法（核对人）**：VideoRepair.swift, retryTheOtherWay, after startRepair(): if repairJob === j { repairJob = nil }. Tried: step 3 shows '这个文件夹不能写入 …', and the other way stays chosen for the next start. Test again: the ordinary press of '换一种修法再试'.
- **改法（检查人，参考）**：If !canStart: repairJob = nil, so that step 3 shows the reason.

## 66. After '修另一个' the warning '两个文件的类型不一样' is skipped, because it is drawn only in step 2 and step 1 now leads straight to the repair.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepairView.swift:147-158 (next step in step 1) and 219 (the only place of pairWarning)
- **会怎样**：A kept .MP4 reference is used for a .MOV of another camera without any warning, and the repair fails.
- **多常见**：People who repair clips of two cameras (old way) one after the other.
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/g3 broken=$W/media/sony_a.MP4 ref=$W/media/ref/sony_ref.MP4 look start end clear broken=$W/media/other.MOV look say=G1 png=g3_step1 start end say=G2 png=g3_result (other.MOV = line 1284 cut to 80 %)
- **核对人怎么看**：pairWarning is drawn only in step 2 (VideoRepairView.swift:219), and after '修另一个' step 1 leads straight to step 3. The warning is only a guess from the file extension, and the repair fails visibly anyway.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b63.py 66: an .MP4 reference kept for a .MOV: pairWarning is set, step 1 goes on to '下一步：修复' without it (V/png/b66_step1.png).
- **改法（核对人）**：VideoRepairView.swift, brokenSection, below the HintChip that names the reference: if let w = state.pairWarning { Notice(text: w, icon: "exclamationmark.triangle.fill", tone: .warning) }. Tried (V/png/fix_b66_step1.png). Test again: DJI and ProRes clips show no such notice.
- **改法（检查人，参考）**：Show pairWarning in step 1 too, or lead to step 2 when there is one.

## 67. A 0-byte file chosen while another video is still being looked at leaves '正在看这个视频…' spinning forever.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATDoctorApp/VideoRepair.swift:979 (returns without resetting brokenProbing)
- **会怎样**：The spinner stands beside '0 字节的空文件，修不了' until another video is chosen.
- **多常见**：Rare; needs a quick second choice (longer on a slow disk).
- **检查人的证据**：$W/bin/pagetest3 dest=$W/out/empty broken=$W/media/turn/DJI_0004.MP4 wait=0.05 broken=$W/media/empty.MP4 wait=20 say=K -> probing=true after 20 s; png/k_empty.png. Same in 1.2.2.
- **核对人怎么看**：setBroken returns at line 979 without resetting brokenProbing. The first video's answer is then ignored because the choice has changed, so the spinner never ends. Choosing another video heals it. The same in 1.2.2.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b58.py 67: kind=empty and probing=true after 6 s, '正在看这个视频…' beside '0 字节的空文件，修不了' (V/png/b67.png). Chosen alone, the empty file is fine.
- **改法（核对人）**：VideoRepair.swift:979: if brokenSize == 0 { brokenProbing = false; brokenKind = .empty; return }. Tried: probing=false. Nothing else depends on it.
- **改法（检查人，参考）**：if brokenSize == 0 { brokenProbing = false; brokenKind = .empty; return }

## 68. For iPhone ProRes without a spare index the progress bar runs to 98 %, falls back to 0 and runs again.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuildRun.swift:114 and 467 (two searches report the same phase)
- **会怎样**：'找画面' is gone through twice, the bar jumps back.
- **多常见**：Every ProRes repair that needs a reference.
- **检查人的证据**：$W/tools/progress.py on the output of rebuild-index --progress-json for $W/media/pr/IMG_0001.MOV: 0 -> 98 %, 0 -> 100 %. DJI only ever goes forward.
- **核对人怎么看**：The search for the spare index and the search with the reference report the same phase (IndexRebuildRun.swift:112-134), so the bar runs twice. Only to be seen on slow disks or with large files.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b68.py (700 MB of line 3014, 15 ms per read): finding 0 -> 0.99, back to 0.02 -> 0.98, then writing.
- **改法（核对人）**：A private 'share' (from, to) used in tick() for .finding: (0, 0.5) for the first search when a reference is given, (0.5, 1) for the second; (0, 1) without a reference and for recordings that are searched only once. Exact lines in core.diff. The reviewer's other idea, not reporting the first search, would leave the bar standing still for half the time. Tried: 0 -> 0.49 -> 0.99, then writing. Test again: a clip with a spare index (one search) and DJI.
- **改法（检查人，参考）**：Give the search for the spare index its own share of the bar, or do not report it when a reference is there.

## 69. The guide says that iPhone videos show size and rate in step 1; only ProRes ones do.

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：docs/SOP.md:198; Sources/ExFATDoctorApp/VideoVisuals.swift:295 (only when look.head exists)
- **会怎样**：Ordinary iPhone videos show only the bytes, and the action camera shows only 'DJI' instead of its model.
- **多常见**：Every ordinary iPhone video; only the guide's words are wrong.
- **检查人的证据**：Pictures $W/png/iphone_b_step1.png, apac_step1.png (line 12395), ac103_step1.png (line 10).
- **核对人怎么看**：SOP.md:198 says 'DJI 和 iPhone 的视频，还会写出画面大小和帧率，DJI 的连机型一起写出来'. Ordinary iPhone videos show neither, and the action camera in the collection shows only 'DJI'. Only the guide is wrong.
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b69.py: lines 3028 and 3062 show only the spare index and the bytes (V/png/b69_3028.png). V/tools2/names.py: lines 6, 10 and 1266 are called just 'DJI', lines 2588 and 1208 carry their full model name.
- **改法（核对人）**：SOP.md:198: "DJI 的视频，还会写出画面大小和帧率，认得出的机型也写出来；iPhone 的 ProRes 也写出画面大小和帧率。" Nothing to test.
- **改法（检查人，参考）**：Guide: 'DJI 和 iPhone 的 ProRes 视频，还会写出画面大小和帧率'.

## 70. A refused ProRes reference can be explained with two equal sizes ('坏的是 3840 × 2160，这段是 3840 × 2160').

- **级别**：minor（检查人原来写 minor），核对人 c：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:293 (another header length also counts as .otherSize); Sources/ExFATDoctorApp/VideoRepair.swift:1123-1124
- **会怎样**：The text says that the size differs although only the length of the description in front of the pictures does.
- **多常见**：Rare.
- **检查人的证据**：From the code only. All 24 ProRes clips here have the header length 148, so no natural case could be shown.
- **核对人怎么看**：IndexRebuild.swift:293 returns .otherSize also when only the header length differs, so the sentence can name two equal sizes. No natural case: all 24 iPhone ProRes clips have the same length (148).
- **核对人的证据**：V=<review>/work/verify_c. V/tools/b70.py, a made-up copy of line 3162 with the header length changed from 148 to 84: '画面大小不一样：坏的是 3840 × 2160，这段是 3840 × 2160。' on the page, the same on the command line.
- **改法（核对人）**：IndexRebuild.swift:293 as two lines: if width != reference.width || height != reference.height { return .otherSize }; if header != reference.header { return .otherKind }. The existing words of .otherKind fit. Tried: the page says '这段不是手机用 ProRes 直接录出来的 …'. Test again: all 24 ProRes clips still find their references.
- **改法（检查人，参考）**：Return .otherKind (or a case of its own) when only the header differs.

## 73. A repaired clip is turned the way the reference was filmed, not the way it was filmed itself, and the page says it is repaired without errors.

- **级别**：minor（检查人原来写 bad_result_called_good），核对人 a：real
- **在哪**：Sources/ExFATCore/MovieIndex.swift:493 (track header with the rotation copied from the reference); Sources/ExFATCore/ClipLook.swift:24-44 and IndexRebuild.swift:282-296 (choice of the reference does not look at rotation)
- **会怎样**：DJI and iPhone ProRes without a spare index: the new index takes the rotation from the reference. A clip filmed upside down or upright next to a level one comes out turned by 180 or 90 degrees, and a level clip next to a turned one is turned as well. Exit 0, holes 0, framecheck 0 errors. The program itself picks such a reference ("自动选好了"). Neither the page nor the guide mentions it.
- **多常见**：About 1 % of the DJI and ProRes clips here (6 of 558). More often for people who film upright. On iPhones the orientation changes often between clips with the same settings (41 recordings of one app: 38 turned by 180 degrees, 3 level), but there only ProRes without a spare index is hit.
- **检查人的证据**：W/rot_test.py 2609:2608 2610:2609 11026:11025 11027:11026 (W/rot_test.log): 4 of 4 exit 0, 520 to 748 pictures, 0 errors, rotation of the reference. 2609: original [-1,0,0,-1], repaired [1,0,0,1]; 11026: original [0,-1,1,0], repaired level; 2610 and 11027 were level and are now turned. The program's own ClipLook.reference, run on 570 DJI and ProRes originals (W/refchoice.jsonl, W/rc_eval.log): 558 get a reference, 6 get one with another rotation (2609, 2610, 11026 to 11029). iPhone ProRes: W/rot_iphone.py, clip 3031 (upright) with a level copy of itself as reference: exit 0, 263 pictures, 0 errors, rotation lost.
- **核对人怎么看**：True: the track header, and with it the direction, is copied from the reference, and nobody says so. I lower the severity: the pictures themselves are right, the user sees it at once, any player or editing program can turn it, and untrunc did the same before. It hits 3 of 490 Pocket 3 recordings here, only when the neighbour was held differently.
- **核对人的证据**：P = <review>/work/verify_a, P/w32.py. 2609 with 2608, 2610 with 2609, 11026 with 11025 and 11027 with 11026: exit 0, framecheck 0 errors, direction of the reference instead of its own. P/w33.py over all 545 DJI clips: for the Pocket 3 the note 2.5.1 and the matrix of the index always agree (487 without the note = level, 1 with value 1 = 180 degrees, 2 with value 5 = a quarter turn). The action camera has 9 turned clips without any such note. Code: MovieIndex.swift:493.
- **改法（核对人）**：Built and tested (fixes.diff in <review>/work/verify_a). ClipHead.turn = Notes.field(stream, 5, 1) value. In make(), after fromGroups: if the camera is a Pocket 3 and the value is missing, 1 or 5, d.tracks[0].turn = mine.turn ?? 0. Where 'tkhd' is written, replace the first 32 bytes of the matrix: level (1,0,0,0,1,0,0,0); 1: (-1,0,0,0,-1,0,width,height); 5: (0,-1,0,1,0,0,0,width). Result: all pairs above get their own direction, all others unchanged. With this, no special choice of the reference is needed.
For the action camera and ProRes the direction cannot be known. One sentence in SOP 4.7 is enough: '画面的方向跟参照视频一样，歪了就在播放器里转一下'.
Test again: both header versions (the matrix lies at byte 40 or 52) and a clip whose start is lost (the direction then stays the reference's).
- **改法（检查人，参考）**：DJI: the clip's first note tells the orientation on the Pocket 3 (field 2.5.1: 1 = 180 degrees, 5 = 90 degrees, missing = level). Compare it with the reference, prefer a reference with the same value, otherwise set the matrix from it. Where it is not known (Action 2, ProRes), say in the result that the orientation comes from the reference.

## 79. Appendix C claims more than the logs show: the 37,000 random cases ran on small made-up files, and the big totals are added up over several builds.

- **级别**：minor（检查人原来写 minor），核对人 a：real
- **在哪**：docs/SOP.md:416, 418, 422, 424
- **会怎样**：SOP:416 says about the whole list that copies of real videos were used; the random cases at :424 ran on 8 pairs of small self-made recordings. The totals at :418 (over 800 places, a million pictures, 5 clips above 4 GB) mix builds. With the final code the logs show 210 cuts and 144,029 pictures. The clips above 4 GB ran with an earlier build. The 41 damage patterns at :422 did not uncover the sound faults reported above.
- **多常见**：Only readers of the appendix.
- **检查人的证据**：Author's fuzz.py (first lines and the list of pairs) and fuzz_*.log; regress11a, b, c.jsonl (20 + 18 + 172 cuts, 43 DJI and 11 ProRes clips); big.log against the dates of the sources. My own run with the packaged program on one clip above 4 GB (598 cut at 4.7 GB, W/res_big.log): 19,528 of 19,528 pictures and 15,249 pieces of sound exact, 0 errors, so no wrong result was found there.
- **核对人怎么看**：The numbers in appendix C are not wrong, but they claim more than the logs show. The large totals add up runs of several builds, the files over 4 GB were run with an earlier build, and the 37,000 random cases ran on small made-up recordings although SOP.md:416 says that everything used copies of real videos.
- **核对人的证据**：P = <review>/work/verify_a; I read the author's logs in video_rebuild_work (read only) and added them up. Final build (cli_k), regress11a/b/c: 210 cuts, 144,029 pictures, 0 bad. big.log comes from the earlier cli_f. fuzz_31 to fuzz_33: 37,550 cases, 0 wrong, on 8 pairs of small made-up recordings.
- **改法（核对人）**：Words: SOP.md:424 '随机改坏自己生成的小视频（不是真实视频）和参照视频里的数字 …'; in SOP.md:229 and 416 '除了随机改坏的那一项，都用真实视频的副本'; in SOP.md:418 say '几个版本加起来' or give the final build's own numbers. Since the repair code has to change anyway, run the real clips and the five large files once more with the final build and write those numbers.
- **改法（检查人，参考）**：Say at :424 that small self-made recordings were used, and give the numbers of the final build at :418 or run the large files once more with it.

## 80. A ProRes export from a Mac without sound is taken for an iPhone recording and needs one extra failed round.

- **级别**：minor（检查人原来写 minor），核对人 a：real
- **在哪**：Sources/ExFATCore/IndexRebuild.swift:304-317 (isFromApple)
- **会怎样**：Files written by Apple's frameworks on a Mac start like iPhone files. Without a sound track rebuild-index refuses them (reason layout), and only then is untrunc offered. Version 1.2.2 repaired them at once.
- **多常见**：Rare; the second round succeeds.
- **检查人的证据**：W/silent.sh and W/silent/both.log: self-made export cut to 60 %: clip-info "ProRes · 2004×1080 · 60 帧 · 用这段参照视频重建不了", rebuild-index exit 2, untrunc 301 pictures, 0 errors. An export with sound is not taken for an iPhone clip. How the page goes on is read from VideoRepair.swift:792-803.
- **核对人怎么看**：A ProRes export of a Mac starts like an iPhone file, so the page begins with rebuild-index, which refuses a reference without sound (layout). The page then offers '换一种修法再试', and untrunc gets everything. One needless round, no loss, rare.
- **核对人的证据**：P = <review>/work/verify_a, with the reviewer's made-up exports. prores_c.mov cut to 60 % with prores_d.mov: clip-info '用这段参照视频重建不了', rebuild-index exit 2 (layout), untrunc 301 of 301 pictures with 0 errors. VideoRepair.swift, seeWhetherOtherWayHelps(): failure == .layout offers the other way.
- **改法（核对人）**：It can stay as it is. If changed: in repairWay (VideoRepair.swift) take .untrunc when look.head.kind == .prores, spareIndex is false and the chosen reference has no sound track. I did not build this. Test then that iPhone ProRes without a spare index still goes to rebuild-index, and that the badge and the sentence in step 2 follow the choice.
- **改法（检查人，参考）**：When the head is ProRes without a spare index and the chosen reference has no sound track, go to untrunc directly.

## 81. The self-test does not notice 31 of 45 deliberate mistakes in the new code, among them holes that are not reported, wrong speed and overwritten files.

- **级别**：minor（检查人原来写 minor），核对人 a：real
- **在哪**：Sources/ExFATCore/SelfTestRebuild.swift; docs/SOP.md:426 (上面这些测试的缩小版)
- **会怎样**：Still 36 of 36 with these mistakes. iPhone ProRes: start of the sound ignored (m03), hole not reported (m06), torn picture kept (m07), no silence behind a hole (m08), missing part of the spare index not noticed (m24), pictures of another size accepted (m31), reference of another size accepted (m32), clip's own rate ignored (m33). Spare index: later track start ignored (m04), loss at the end not reported (m05), impossible times accepted (m23). DJI: reference with another rate, codec or camera accepted (m09, m10, m11), notes out of order behind a hole (m12), torn picture kept (m14), sound 21 or 64 ms late behind a hole (m25, m26), unreadable sound not counted (m27), edited reference accepted (m30). General: data box above 4 GB 8 bytes too small (m15), places cut to 32 bits (m16), --piece places wrong (m17), place and camera copied from the reference (m18), date 66 years off (m19), source became shorter (m21), automatic choice ignores the settings (m35), half picture at the cut accepted (m36), exit code always 0 (m37), existing file overwritten (m39), fsync failure ignored (m45). Noticed: m01, m02, m13, m20, m22, m28, m29, m34, m38, m40 to m44.
- **多常见**：Matters at the next change of the code, not for today's users.
- **检查人的证据**：W/mut/mutate.py (every change one at a time, 45 of 45 built), W/mut/results.jsonl. Harm on real clips, W/harm.py and W/harm.log: m06 turns a hole into exit 0, holes 0; m05 hides 2.4 s lost at the end; m33 plays a 24 fps clip at 30 fps; m19 gives the year 1960 instead of 2026; m39 overwrites an existing file; m26 puts the sound 0.070 instead of 0.006 s off; m07 leaves 3,987 decoder errors. The two sound faults above are not noticed either.
- **核对人怎么看**：No harm for today's users, but the self-test would not notice if these faults came in with the next change, and the findings above make changes necessary. The guide says the self-test covers a reduced version of all these tests; for the points below it does not.
- **核对人的证据**：P = <review>/work/verify_a, P/w14.py, P/w14.log. My own build with 12 of the reviewer's 31 mistakes, switched one at a time (m05, m06, m08, m09, m10, m17, m19, m24, m26, m32, m33, m39): the self-test passes 36 of 36 with each of them. The other 19 I know only from his results file.
- **改法（核对人）**：Add to SelfTestRebuild: a ProRes clip with a hole in the middle and one with a damaged start (check holes, lost seconds, and sound within 0.06 s of its picture); a lost end with a spare index; a refused reference for rate, codec, camera and, for H.264, depth; the date; an existing output that must not be overwritten; --piece with --start. For the fixes above: made-up DJI recordings with the camera's clock and one with a foreign second half, a spare-index recording with one wiped cluster (badPictures 1), and one with a foreign fragment. Afterwards run the 12 mistakes again (P/mut holds them); each must make at least one check fail.
- **改法（检查人，参考）**：Add a few cheap checks: a ProRes clip with a hole in the middle and one with a damaged start (holes, lost seconds, sound within 0.06 s), loss at the end with a spare index, a refused reference for rate, codec, camera and size, the date, an output name that already exists, and a sparse file above 4 GB on APFS.

# 核对人另外看到的

## 核对人 a

P = <review>/work/verify_a

OTHER REAL DEFECTS

(a) bad_result_called_good, DJI and phone H.264/H.265: a wiped cluster inside ONE picture is noticed by nobody. framecheck reports 0 errors, rebuild-index exits 0 and the page says '修好了，逐帧检查没有错误'. Line 2901, reference 2889, 64 KiB of zeros at 19972096: 44 % of the picture is wrong for 30 pictures (1 s); at 9355264: 23 % for 30 pictures (P/w13.py, P/w13b.py, P/w21.py). Line 12395: see id 6. Such parts can never hold three zero bytes in a row, so it can be seen while copying: PictureCheck in P/fixes.diff finds all the visible ones. Random or foreign bytes inside one picture are noticed in only 5 of 12 cases (P/w22.py). ProRes is fine: framecheck reports it (4 of 4). The title '逐帧检查没有错误' therefore promises more than the check can see, also when a video is checked on its own.

(b) minor, DJI: the last half second in front of a hole plays sound from behind the hole. 19 of 30 random holes in line 597 and 13 of 40 in 2901, up to 1.17 s off; behind the hole the sound is in step again. Cause: the camera writes sound later than its picture, so the first pieces behind the hole belong to lost pictures and are laid in front of it. Better: silence there. I did not build this.

(c) minor, command line only: a gap of one picture is printed as '约有 0.0 秒认不出来' (%.1f). The page already shows at least 0.1.

THE PATCH
P/fixes.diff (347 changed lines against the snapshot) applies cleanly with patch -p1. It holds the fixes for ids 1 to 13, 71 to 74 and (a). The whole package including the window program compiles with it.

Tests with the final state of the fixes, or with a state that differs only in parts the test does not reach:
- Genuine, only cut recordings give the same result as before: 160 DJI cuts, 175 ProRes cuts, 7 phone recordings, plus 74 cuts with about 454 fragments. No picture was wrongly called bad.
- Video part of the self-test: 36 of 36.
- Random damage to real pieces, final rules: 7635 cases, no crash, nothing outside the file, no senseless times (P/w25.py). Against the packaged program: 4831 cases, nothing refused that was repaired before (P/w26.py).
- The author's fuzz.py ran 1632 cases with 0 wrong on a slightly earlier state, before the last changes to ids 1, 8, 11 and 73.

Two weaknesses of my own first version came up in these tests and are corrected: the rule for id 8 refused badly damaged short pieces, and the rule for id 1 dropped the rest of a film behind a doubled part. The author should read the patch as a proposal, not merge it unseen.

WHAT I DID NOT DO
- The window program was never started. All page texts are taken from the source and worked out from the report and framecheck.
- No test on a real bad disk.
- 19 of the 31 mistakes of id 81 not repeated.
- The 'before' run of line 1269 (id 3) and ProRes RAW (id 75) not done.
- The change for id 80 not built.
- The five files over 4 GB not run with the fixes.

I found no case where an original or another existing file could be changed, and no hang. Nothing outside my folder was changed.

## 核对人 b

V = <review>/work/verify_b.

1. ProRes without a spare index: pictures that stood still put the sound seconds late, 修好了. Real, undamaged clip, line 3178: pictures 13991 and 14000 last 2.29 s and 0.33 s longer than the others (about 583 s into the clip); the clip has no spare index. The program gives every picture the same time. Proof, V/lib/t3178.py: a 625 MB piece around that place, reference 3168, packaged program: rc 0, 修好了, sound -0.023 s, then +2.315 s, then +2.648 s beside the picture up to the end of the piece. The tables show that nothing later takes it back, so a cut recording would keep it for all the rest. The guide says at most 0.05 s. 1 of the 24 iPhone ProRes clips. It is the mirror image of 19. A rule that found both places with the right length and nothing in the other 23 clips (29,077 pieces, V/lib/held.py): when the sound runs more than 0.2 s ahead of its middle and all later pieces stay ahead, the picture before lasted longer by that amount, rounded to whole pictures. Only simulated, not built.

2. DJI: about half a second of sound in FRONT of every hole belongs to another moment. V/lib/hole.py, packaged program: line 2609 by 2608 with an 8 MB hole: from 0.53 s before the hole the sound is 0.875 s off, behind the hole -0.007 s. Line 1530 by 1526 with 4 KB damaged: for 0.5 s before the hole 0.341 s off, although all the right sound is in the file. DJI writes sound about 0.5 s after its picture, but the program joins at the place in the file, not at the time. The guide promises step only behind the bad place, which is true. Minor.

3. An empty rest is never mentioned in the rebuild way. `report.blankAtEnd` is set (IndexRebuildRun 72) but nothing in the window program or the command line reads it, and lostAtEnd is then 0. 60 MB of line 1316 + 3,000 MB of one and the same byte: rc 0, 2.88 s, nothing said. Leaving it out of the loss is meant (a camera may reserve room), and the older way does the same, but the guide itself warns that 1.2.1 could leave such empty stretches in a copy; a line such as 文件后面是空的（约 X GB） would help.

4. Beside 39: if only the spare index itself is damaged, what is left of that box is taken as 0.05 s of sound and shifts the rest to +0.060 s (V/lib/t39b.py). Harmless.

About my tested copy: all changes together are V/out/all_fixes.diff, built in V/fix. The window program compiles with them and was not started. The video self-test passed 36 of 36. Unchanged results against the packaged program: 9 ProRes cuts, 3 pieces with split sound, 5 DJI clips (one at full length).

Not reached: the DJI code for 90 degrees; any check in the real window; the DJI hole for 40, the memory limit for 47 and the change for 48 are not built; the unit tests and the other parts of the self-test were not run; files over 3.2 GB were not repaired with the changed program; equal H.265 parameter sets for 8 and 10 bits are proven only for the Pocket 3.

## 核对人 c

V=<review>/work/verify_c

OTHER DEFECTS
1. Old way, also in 1.2.2 (UntruncSays.swift:97-98): when less than about 1 MB lies behind the place where untrunc gave up, isBlank returns true ('nothing there') without looking, and the page is green. Proof: V/tools2/noticed1.py, the first 2,225,272 bytes of line 3143 (55 whole pictures), reference line 3125. In one of five runs untrunc gave up at 67.88 %, 38 pictures, kind=good, no hint. At a low bit rate 1 MB is several seconds. Smallest change: let from = min(Int64(Double(size) * …) + size / 5000 + (1 << 20), max(0, size - 4096)), so that at least the last 4 KB are looked at. Not tried. Afterwards test plain cuts of clips with a varying bit rate, because the 'tooShort' rule (VideoRepair.swift:718) has been silenced by the same 'true'.
2. The same input gives different untrunc results from run to run: in those five runs 14 pictures four times, 38 pictures once. So '再修一次' can help in the old way even when no disk was at fault.
3. clip-info with a reference on a 0-byte broken video says '用这段参照视频重建不了' with exit code 0 (seen in the safety reviewer's log info_stop.log; I did not run it myself).
4. The failure of 63 shows the person a raw path inside the app (VideoRepair.swift:637, error.localizedDescription).
5. After the fix of 49, step 2 still asks only for size and rate (VideoRepairView.swift:231-238). For H.264 the colour depth should be named there too, otherwise the person does not know which clip to pick.

WHAT I COULD NOT REFUTE, AND WHAT I LOWERED
None of the 32 fell. I lowered 28, 29 and 55 to minor, and 54 turned out worse than described. Reviewers' proposals that would do harm or fall short: 26, 28, 30, 33, 35, 50, 54 and 62 (reasons in each fix).

THE PATCHES
V/out/patches/core.diff and page.diff apply to the snapshot without rejects and give exactly the sources I built (exfat-doctor and the app product; the app was not started). The video part of the self-test passes 36 of 36. Five ordinary repairs (Sony, Ninja ProRes, iPhone ProRes, DJI, iPhone with a spare index) give the same outcome on the old and the changed page (V/tools2/normal.py). The changes to SOP.md are only described in the verdicts, not in the patches.

WHAT I DID NOT GET TO
- No real exFAT or FAT card and no really hanging disk: 56 was tried with a pretended file system, 57 with delayed answers.
- The author's 41 damage patterns, 805 cut places and the clips over 4 GB were not repeated with the patches.
- Foreign pictures in ProRes (54) stay unrecognised.
- The page was driven without a window, through its real source files.
- All my files are still in V (about 17 GB); nothing outside it was changed and nothing of mine is still running.

# 各检查人查了什么、没查什么

## find

**查了**：Read line by line: IndexRebuild.swift, IndexRebuildRun.swift, AACFrames.swift. In parts: ClipLook.swift, MovieIndex.swift, main.swift (rebuild-index, clip-info), VideoRepair.swift, VideoRepairView.swift, docs/SOP.md 4.7, 6 and appendix C.

Tool written from scratch (judge.py with my own moov parser mp4idx.py in <review>/work/find): compares offset, size, time, composition offset and key flag of every sample of every track and the distance between sound and picture.

What passed:
- 1,027 cuts in 23 DJI clips, 13 of them not used by the author (lines 14, 597, 601, 1317, 1331, 1341, 1459, 1460, 1499, 1511, 2904, 11031, 11032): inside and behind the first picture, after 0.3 to 2.2 s, on borders, 1 to 3 bytes beside them, inside notes and sound, random. All 1,003 results are right in every sample; the other 24 stopped with exit 2 (23 of these cuts lie inside the very first picture, 1 was a random place).
- Modes: 720p, 1080p, 4K, 5.1K, vertical, 23.976 to 119.88 fps, 8 and 10 bit, H.264 and H.265, with and without sound.
- 246 cuts with a rough but fitting reference (other day, 0.2 s long, other ProRes rate): right; ProRes sound at most 30 ms off, which cannot be known.
- 60 cuts in 12 iPhone clips with a spare index: no wrong sample.

Where it broke:
- Foreign data: 131 random trials in DJI clips (3 more with iPhone data in a DJI clip were refused correctly), 24 with a spare index, 40 in ProRes, and single examples with the packaged program.
- 220 random holes (zeros or noise, 16 KiB to 8 MiB) in 8 clips, empty ends, lost starts, wrong references.

For the proposed fixes: camera clock and picture number in the notes of all 545 DJI recordings against their index; the joints of the spare index in 30 iPhone clips.

Which program: the named examples ran with the packaged program and framecheck, except soundgaps_dry.py. The larger series (fd_*.jsonl, holes*.jsonl, the cuts) ran in my own build of the snapshot with unchanged finding code that writes only the new index; dry_check.py gives the same result as the packaged program.

Honest note: my folder exceeded the 25 GB limit for some minutes (about 43 GB) through the Swift compiler's cache; it is about 10 GB now. No recording was opened for writing, nothing outside my folder was changed, no file was deleted.

**没查**：- The window program was not started: the words on the page are taken from the code, not seen.
- --piece mode and the untrunc way for other cameras.
- Version 1.2.2 was only read, not run, so nothing here is a measured comparison with it.
- DJI clips over about 4 GB were looked at only through their index and notes.
- iPhone H.265 with foreign data: only one pair with a result (3139/3146). In a second pair (3033/3027) the cut came before the spare index, and the program refused correctly.
- ProRes other than 'apch' (LT, Proxy, 422, 4444), and ProRes with one sound track in 1080p.
- Slow-motion clips (shot fast, played slowly) and time-lapse clips of DJI do not exist here. 119.88 fps was tested.
- Pictures that really last longer inside a recording (line 1267 near its end, line 3178) were only seen in the index; their small error in time was not measured.
- A file with only its first bytes lost but its normal index intact.
- The fixes proposed for anything but the DJI clock check were not built. The clock check was built and tried only in my copy, without changing the report texts.

## write

**查了**：Read: MovieIndex.swift and IndexRebuildRun.swift completely; the relevant parts of IndexRebuild.swift, ClipLook.swift, VideoRepair.swift, VideoRepairView.swift, main.swift; SOP 4.7 and appendix C.

Repaired with the packaged 1.3 and compared box by box under moov with the ORIGINAL by my own parser: 40 repairs of 38 clips.
- 13 DJI: 11026, 11027, 1335, 1205, 2609, 1460, 1267, 1269, 2885, 1316, 2906, 1318, 582 (Pocket 3, Mavic 3 Pro, action camera; 720p to 5.1K, 8/10 bit, H.264/HEVC).
- 18 iPhone HEVC/H.264 through the spare index: 3, 1313, 3023, 3027-3030, 3032-3034, 3057-3059, 3061-3063, 12395, 12396.
- 7 iPhone ProRes, with and without spare index: 3014, 3015, 3031, 3162, 3166, 3167, 3170.
Several cuts were over 1 GB, one was 4.56 GB (64-bit mdat and co64).

Also parsed from the indexes alone: all 545 DJI, 24 ProRes and 137 other iPhone clips. The program's own automatic choice of reference was run for all 569 DJI/ProRes clips.

Right in all of them apart from the findings: place and size of samples, key pictures of the picture track, decode times, ctts/cslg, time scales, language, handlers, edit lists, left track references, stsc/stco/co64, mdat size, DJI timecode sample, djmd/dbgi and mebx tracks. The spare-index way keeps its own date, place, camera notes, rotation and Dolby Vision marks.

Results were read to the end with AVAssetReader for most cases, with framecheck, and partly with AVPlayer, AVAssetImageGenerator and avconvert. Decoded sound and pictures were compared with the original for 1460 and 12395; sound sync for the 17 clips with AAC run-up; start of the sound in the spare index against the final index for 22 ProRes clips (equal).

Further tries:
- four false lengths in the mdat head for DJI and iPhone (all right)
- a 12 MB hole in a DJI clip (in step again behind it)
- a DJI reference whose own index is partly broken, line 581 (right)
- a soundless reference (see the finding about the page's words)
- cures for five findings tested on copies or in a changed build

**没查**：- DJI results over 4 GB (the author tested them); results of --piece; --sound-ahead.
- DJI HLG recordings: there is none in the list. From the code, an HLG reference for a 10-bit D-Log M clip (or the reverse) would count as the same settings.
- Opening the results in Final Cut Pro, DaVinci Resolve or Photos.
- The window program was not started: the words on the page are taken from its code and from the program's reports.
- The 4-channel first sound track of the Camera app's ProRes clips was compared by place and size only; my checker cannot decode it, neither in the originals nor in the repaired files.
- The jump test was run on 2 HEVC iPhone clips, 1 H.264 iPhone clip and 1 DJI clip. For the other HEVC clips it follows from the same missing group.
- The wrong date was reproduced in 6 repairs; the count over 526 clips is computed from names, file dates and original indexes.
- The soundless DJI reference was made from a copy; the list has no real pair of that kind.
- Copies whose file date is the day of copying (the date of the recording would then be wrong as well when the name has no time) were judged from the code only, so this is not listed as a finding.

## safety

**查了**：READ COMPLETELY: IndexRebuildRun, IndexRebuild, MovieIndex, ClipLook, UntruncSays, SelfTestRebuild, main.swift, VideoRepair, VideoRepairView, MediaFile, FileCalls, the exFAT check in Destination, Volumes, SOP 4.7, section 6 and appendix C, and the differences to 1.2.2. The page's destination check (free space, FAT32, exFAT over 16 TiB) is line for line the same as in 1.2.2.

TRIED, with the packaged 1.3 program or my own build of the unchanged snapshot. All scripts are in <review>/work/safety/exp. No defect unless listed above:
- OUT, 27 kinds: equal to BROKEN or the reference by same spelling, other case, symbolic link, hard link, linked folder, trailing slash or composed/decomposed accents; existing file, folder, dangling link, missing or read-only folder, /dev/null, 255/256-character names, line break and emoji. Nothing was ever overwritten; codes and reasons were right.
- Stops: 120 on DJI (INT, TERM, HUP, KILL), 50 on iPhone with a spare index, 460 within the first 30 ms. Code, JSON line and file always agreed; only kill -9 leaves a part file.
- Write faults: no room at the first byte, in the data and in the index; EIO; fsync and close errors. Read errors at start, middle and end of the broken video and in the reference, also for the iPhone way. Always code 2, the right reason, nothing left.
- BROKEN as folder, empty file, missing, no permission, FIFO, /dev/zero, /dev/random, symbolic link; renamed or removed during the run.
- 400 runs that fail at once: the output pipe always ended within 0.03 s.
- About 40 wrong or extreme option values: no crash.
- Output over 4 GiB: 4,339,917,401 bytes; 18,000 of 18,000 pictures have the original's place and size (compared with my own index reader), 28 of them compared byte for byte.
- Damage at start, middle and end, and sound that is noise or zeros: code, words, JSON and page agree, except as listed.
- The page's real repair job without a window: 40 stops, 40 quits, 40 times the app killed, hanging writes, disk full, read errors, helper killed, 13 odd names. Nothing half-written stayed after a stop, quit or error. When the app itself is killed, the helper ends within 2.3 s, but in 23 of 40 cases it had completed the file under the temporary name.

The checksums of the working copies that I compared before and after were unchanged. Recordings were only read.

**没查**：- No real FAT32, exFAT (also over 16 TiB), network or online-only (cloud) files, and no disk that was really full, failing or pulled out: these were only simulated by an interposed library or read in the code.
- The window program was not started, so what the page shows (badges, hints, buttons) is read from the code; the job behind it was run.
- The pausing of the helper on exFAT disks (stop and continue signals) was only tried by hand with signals.
- How long a run takes on an idle disk was not measured: other jobs kept the disk busy the whole time.
- Not tried: whether the new search for a reference next to the broken video makes macOS download online-only neighbours. The code has no check for such files.
- Not looked at closely, as outside this lens: the quality of finding pictures and sound, the choice between the two repair ways, and the self-test.

## robust

**查了**：My folder W = <review>/work/robust (scripts, data, logs; 15 GB; nothing outside it was changed on purpose: an unfinished self-test start left one nearly empty folder in the system's temporary folder; no process of mine is left).

READ: the seven new files completely, UntruncSays.swift, main.swift, VideoRepair.swift, the reading helpers in MediaCheck.swift and FileCalls.swift, the author's fuzz script, docs/SOP.md 4.7 and appendix C.

FUZZING: own structure-aware mutator for the broken file, the reference and a neighbour in the folder (box sizes 0/1/7/8/2^31/2^32-1/64 bit, counts, descriptions, cut codec boxes, protobuf lengths, AAC frames, spare indexes, fragments, pieces), run through ClipLook.of, the neighbour search, canTry, rebuild and the check that no sample lies outside the new file. AddressSanitizer in every run: about 16,000 cases in a debug build and about 1.28 million in optimised builds, plus one run that I stopped early. Result: no AddressSanitizer report at all. The Swift traps found are findings 4, 8 and 9. After patching those and the wrap-around (finding 11), 1.14 million cases ran without crash, hang or a sample outside the file; one case used 2.7 GB (finding 12).

TRUTH CHECK: 6,000 random natural damages (zeros, 0xFF, noise, data from elsewhere, 512 bytes to 2 MB, 1-5 places) on made-up DJI, iPhone ProRes and ordinary phone recordings, each compared with the original index; the same again for ProRes with the small fix. In the cases logged in detail, no result contained a foreign picture. Sound against picture after a hole was measured for DJI (14 cases, within 0.003 s) and ProRes.

REAL CLIPS (read only or copies of their first part), by line: 3013-3016, 3031, 3162, 3166, 3167, 3169, 3170, 3173, 3175, 3177, 3178; the picture sizes of all 24 ProRes clips of this kind; the notes of 99 DJI clips (3,816 pairs, all fit the length limits); neighbour search timed in five real folders (1.3-4.8 s each).

RUNNING TIME, no defect found: DJI-type fake starts at 0.5, 1 and 2 GB grow linearly (CPU: tag bytes 43/84/171 s, groups with junk between 26/51/101 s, almost-right groups 0.7/1.4/2.8 s), progress at least every 4.8 s. ProRes marks, 'hoov'/'moof' names and blank rests from 64 MB to 1 GB: at most 0.18 s CPU and 84 MB of memory. 1,440 fragments (a 4-hour recording) 0.39 s. clip-info with a reference on 2 GB of zeros, 0xFF or noise 8-11 s on the busy disk. ClipLook.of on recordings of 94 and 311 GB about 15 s. Stop answers within 0.4 s except in the loops named in the findings. Absurd picture durations in a reference are refused, in a spare index they did no harm.

FIXES: for findings 1-4 a small change was tried in W/copy_fix; the packaged self-test 'video' passes 36 of 36 with all of them together.

**没查**：- The window program was not started (forbidden), so everything said about the page is concluded from the code. VideoRepairView, VideoVisuals and DevHarness were only searched, not read. README.md and SOP section 6 were not read.
- No real one-track 1080p iPhone ProRes clip and no real recording with black pictures exist in the list. Findings 1 (one-track case) and 3 are shown on recordings made with the app's own sample generator and Apple's encoder; the two-track case of finding 1 is shown on a real clip.
- Damage in the middle of ordinary iPhone recordings (HEVC/H.264) was only checked with made-up ones.
- All wall-clock times come from a hard disk that others were using; CPU times are the reliable ones. ProRes fake starts were measured only up to 256 MB, a blank ProRes rest up to 1 GB.
- The fixes were checked with the self-test and my own cases, not with the author's 805 cuts.
- The untrunc path and the differences to 1.2.2 were not examined beyond UntruncSays.swift.

## page

**查了**：READ completely: VideoRepair.swift, VideoRepairView.swift, VideoVisuals.swift, UntruncSays.swift, ClipLook.swift and their diff with 1.2.2. In part: IndexRebuild, IndexRebuildRun, MovieIndex, main.swift (rebuild-index, clip-info), App, JobViews, Model; guide 4.7, 6, 7, appendix C; README; the author's pictures of the states.
TRIED: the page's own code of 1.3 and of 1.2.2 compiled without a window (only changes: its trash is a folder of mine, only <disk>) with the packaged exfat-doctor, untrunc and framecheck (byte-identical copies): about 130 runs, about 60 pictures of the page in W/png, where W=<review>/work/page. Scripts in W/tools. All 545 DJI and 24 ProRes clips surveyed for settings, direction, sound layout and the reference the page would choose.
FOUND FINE:
- Quitting during search, writing and check; no helper is left running. The app dying while the helper writes: the helper ends by itself and removes its file. Helper killed: clear text, unfinished file to the trash. Stop at once. A missing exfat-doctor is said before starting.
- Start is blocked while the search for a reference runs. The broken file is never its own reference. Damaged neighbours (7 kinds of damage) are skipped and the next good one is taken. The person is told which reference was chosen.
- Changes of @Published values happen on the main thread; split lines and split UTF-8; ReadPacer lets a paused helper go on before it stops it.
- Date and timecode: a repaired DJI clip keeps its own timecode and does not get the date or place of the reference.
- Which way: up to 4 clips of each of about 40 layouts: only DJI and iPhone go the new way.
- Old way compared with 1.2.2 on 16 cases: same result, pictures, errors and sound everywhere; the estimate differs in 4 (a deliberate new line, 709).
- One real recording without an index (line 12288) and an iPhone clip with spatial sound (line 12395): consistent numbers and texts.

**没查**：- The real window was not clicked through (forbidden); no VoiceOver.
- No real unplugging, sleeping or hanging disk (the hang finding uses a simulated delay); pacing on a real exFAT disk, FAT32 and a disk that fills up while writing were not tried.
- Whether writing to the same disk really hits the lost end of a video (only the preset folder was seen).
- Files over 4 GB through the page.
- H.265 recordings of one model in 8 and 10 bit with different decoder settings: no such pair on this disk.
- The references without sound, the two sound layouts side by side and the leftovers of other recordings were put together by hand from real clips; no natural broken case of these is on the disk.
- AACFrames, SampleRecordings, SelfTestRebuild and the parsing in the core were read only as far as the page depends on them.

## others

**查了**：Read: IndexRebuild, IndexRebuildRun, MovieIndex, AACFrames, ClipLook, UntruncSays, SampleRecordings, SelfTestRebuild, the video part of SelfTest, VideoRepair (also compared with 1.2.2), VideoRepairView, parts of VideoVisuals, the rebuild-index, clip-info and selftest cases of main.swift, SOP 4.7, 4.9, 6, 7 (one sentence) and appendix C, README, and the author's logs.

(a) clip-info on all 12,400 originals against my own reader of their index: 545 DJI clips with an index plus one truncated one, and 24 iPhone ProRes, all recognised with the right size, rate and codec; 66 others with a spare index only; no listed recording of another camera or program was taken for DJI or iPhone (only a self-made silent Mac export was). 242 clips of all 67 layouts cut to 60 % (at most 300 MB). 44 of them go the new way; one (12288) has no reference. The other 43 were repaired both ways: 1.3 better in 42, the same in 1, worse in 0 (80,659 against 460 good pictures), no foreign sample, 0 decoder errors. 32 untrunc runs on 24 Sony and Atomos clips; Sony was fully repaired in 7 of 8 (207 only 120 of 464 pictures, with any reference). One clip above 4 GB (598 cut at 4.7 GB) with the packaged program: exact. Automatic choice of the reference run on 570 originals. Rotation, colour depth (Apple's decoder), start timecode and silent exports tested. Damage tests on iPhone ProRes and DJI: 120 random runs on 5 clips, 120 cluster-sized ones on 2 clips, 22 damaged starts on 3 clips, about 80 aimed at pieces of sound or single pictures. DJI stayed in step behind every hole and damaged start that I looked at in detail.

(b) Every number and promise about video repair in those texts compared with code and logs. Not listed means no contradiction found, for example "不到半秒" (worst 0.506 s) and "最多差 0.05 秒" (worst 0.049 s) for undamaged cut clips, and 300 = 124 + 118 + 22 + 36.

(c) 45 deliberate mistakes, each built and run through the video part of the self-test, 12 of them also tried on real clips. A trial correction for the two sound faults was built in my own copy (W/prores_sound_fix.diff).

**没查**：The window program was not started; what the page says is read from the code. DevHarness.swift, the rest of VideoVisuals.swift and the author's video_tools_test.py (only its logs and case list) were not reviewed, and whether those tests would catch the mistakes that the self-test misses was not checked. No real pair of iPhone ProRes clips with different orientation exists in the list, so that case used a copy with a changed matrix. There is only one 1080p iPhone camera ProRes clip, so its damage tests used the clip itself as the reference. ProRes damage inside the part behind the last spare index was not tried separately. No iPhone recordings from before iOS 18 and no older DJI models without notes are in the list. Only one clip above 4 GB was run with the packaged program. The 60 % copies were limited to 150 to 300 MB, so most long clips were tested only in their first seconds to minutes. The trial correction was checked only on iPhone ProRes clips and with the self-test, not with the author's whole test set.

