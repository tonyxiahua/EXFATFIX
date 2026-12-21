import json,sys
d=json.load(open(sys.argv[1]))
def show(k,v,ind=0):
    if isinstance(v,str): print(' '*ind+f'{k}: {v}')
    elif isinstance(v,list):
        print(' '*ind+f'{k} [{len(v)}]')
        for i,x in enumerate(v): show(str(i),x,ind+2)
    elif isinstance(v,dict):
        print(' '*ind+f'{k}:')
        for a,b in v.items(): show(a,b,ind+2)
    else: print(' '*ind+f'{k}: {v}')
for k,v in d.items(): show(k,v)
