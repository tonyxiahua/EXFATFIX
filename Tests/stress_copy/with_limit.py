import subprocess,sys
try:
    r=subprocess.run(['/usr/bin/python3','-I',sys.argv[2]],timeout=float(sys.argv[1]))
    sys.exit(r.returncode)
except subprocess.TimeoutExpired:
    print('TIME LIMIT'); sys.exit(99)
