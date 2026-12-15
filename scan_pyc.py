import marshal, sys

def scan_code(c):
    if not hasattr(c, 'co_consts'): return
    for const in c.co_consts:
        if isinstance(const, str):
            if '마음' in const or '바다' in const or 'wake' in const.lower():
                print(repr(const))
        elif hasattr(const, 'co_consts'):
            scan_code(const)

f = open(r'C:\Users\baak_jun\Downloads\OnMomHome-Decompile\OnMomHome-Portable.exe_extracted\onmom_client\main_window.pyc', 'rb')
f.read(16)
c = marshal.load(f)
scan_code(c)
