#!/bin/zsh
# one.sh OUTDIR SCRIPT [args…]  : runs one test with a time limit; output in OUTDIR/SCRIPT_args.out
O=$1; s=$2; shift 2; D=${0:A:h}; n="$s${1:+_}${(j:_:)@}"; a=$(date +%s); cd /
perl -e 'alarm 420; exec @ARGV' /usr/bin/python3 -u -I $D/tests/$s.py "$@" > "$O/$n.out" 2>&1; echo "$n: exit $? after $(( $(date +%s) - a )) s"
