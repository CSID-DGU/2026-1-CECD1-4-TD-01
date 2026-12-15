import marshal

def patch_code(c):
    new_consts = []
    changed = False
    for const in c.co_consts:
        if isinstance(const, str) and '마음' in const and '(?<!' in const:
            # New regex that is much more forgiving
            # Matches 마음아, 마으마, 마 음아, 맘아, 마마, 바다 (known Whisper error)
            # Removing negative lookarounds to allow it to be embedded in phrases
            new_regex = r'마\s*음\s*아|마\s*으\s*마|맘\s*아|마\s*마|바\s*다'
            new_consts.append(new_regex)
            changed = True
        elif isinstance(const, str) and '대화를 시작하려면' in const:
            # We don't strictly need to change this if the wake word is still somewhat "마음아"
            new_consts.append(const)
        elif hasattr(const, 'co_consts'):
            patched_const, c_changed = patch_code(const)
            new_consts.append(patched_const)
            changed = changed or c_changed
        else:
            new_consts.append(const)
    
    if changed:
        return c.replace(co_consts=tuple(new_consts)), True
    return c, False

# Read from original backup
with open(r'C:\Users\baak_jun\Downloads\OnMomHome-Decompile\OnMomHome-Portable.exe_extracted\onmom_client\main_window.pyc.bak', 'rb') as f:
    header = f.read(16)
    c = marshal.load(f)

new_c, changed = patch_code(c)
if changed:
    with open(r'C:\Users\baak_jun\Downloads\OnMomHome-Decompile\OnMomHome-Portable.exe_extracted\onmom_client\main_window.pyc', 'wb') as f:
        f.write(header)
        marshal.dump(new_c, f)
    print("Patched successfully with relaxed regex.")
else:
    print("No changes made.")
