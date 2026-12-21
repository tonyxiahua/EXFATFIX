#!/bin/zsh
# release-build test run: CLI from inside the packaged app, test image /dev/rdisk15 (verified: T16 disk image, not mounted)
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; T=$S/timg
P=/Volumes/Rescue/_rescue_work/ExFATDoctor
CLI="$P/dist/exFAT硬盘医生.app/Contents/MacOS/exfat-doctor"
R=$S/reltest_$(date +%H%M%S); mkdir -p $R; cd /
echo "== results in $R"
echo "== usage"; "$CLI" | head -2
echo "== list"; "$CLI" list
echo "== check sim"; "$CLI" check /dev/rdisk15 --json $R/sim_report.json --md $R/sim_report.md > $R/check.out 2>&1; echo "check rc=$?"
/usr/bin/python3 -I $P/Tests/fixtures/make_test_image.py score-report $R/sim_report.json $T/sim_expected.json > $R/score_report.txt 2>&1; echo "score-report rc=$?"; tail -3 $R/score_report.txt
echo "== extract sim"; "$CLI" extract /dev/rdisk15 $R/ext --log $R/ext_log > $R/extract.out 2>&1; echo "extract rc=$?"
/usr/bin/python3 -I $P/Tests/fixtures/make_test_image.py score-extract $R/ext $T/sim_expected.json > $R/score_extract.txt 2>&1; echo "score-extract rc=$?"; tail -3 $R/score_extract.txt
echo "== verify extract"; "$CLI" verify $R/ext --log $R/ext_log --tag extract > $R/verify.out 2>&1; echo "verify rc=$?"; tail -3 $R/verify.out
echo "== copy test"; /usr/bin/python3 -I $P/Tests/fixtures/copy_test.py "$CLI" $R/ctest > $R/copy_test.txt 2>&1; echo "copy_test rc=$?"; grep -c "^  ok" $R/copy_test.txt; grep "FAIL\|failed" $R/copy_test.txt | tail -5
