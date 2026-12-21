#!/bin/zsh
# gives the RAM volumes up and makes new, empty ones (nothing on a real disk is touched)
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/machine
cd /
for v in sA sX dA dH; do /usr/bin/python3 -I $M/vols.py detach $v | tail -1; done
/usr/bin/python3 -I $M/vols.py make sA apfs 400 && /usr/bin/python3 -I $M/vols.py make sX apfsx 200 && /usr/bin/python3 -I $M/vols.py make dA apfs 500 && /usr/bin/python3 -I $M/vols.py make dH hfs 500
