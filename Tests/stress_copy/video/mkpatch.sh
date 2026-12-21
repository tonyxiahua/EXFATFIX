# makes VideoTools/untrunc-exfatdoctor.patch from src_a (as it was) and src_b (changed)
cd ${0:A:h}; { echo "Changes of exFAT 硬盘医生 to untrunc v1-80844ce (https://github.com/anthwlock/untrunc, GPL-2.0), 2026-12-12:"
echo "1. it stops, and says so, when a video cannot be read to its end or the new one not be written;"
echo "2. it reads the sequence parameter set of H.264 videos right (it began one byte too early, and did not know the High profiles), and knows from it where a picture ends;"
echo "3. it says where a long stretch of the video is blank."
echo; for f in file.h file.cpp mp4.cpp hvc1/picture_order.cpp avc1/avc-config.cpp avc1/sps-info.cpp avc1/nal-slice.cpp; do diff -u src_a/src/$f src_b/src/$f; done | sed -E 's/^(---|\+\+\+) src_[ab]\/(src[^	]*).*/\1 \2/; s/^--- src/--- a\/src/; s/^\+\+\+ src/+++ b\/src/'; } > untrunc-exfatdoctor.patch
