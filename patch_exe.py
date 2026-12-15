import os

exe_path = r'C:\Users\baak_jun\Downloads\OnMomHome-공유용-v15-20260802\OnMomHome-Portable.exe'
with open(exe_path, 'rb') as f:
    data = f.read()

target = r'(?<![가-힣])마음\s*아(?![가-힣])'.encode('utf-8')
replacement = r'마음아|마으마|맘아|바다|맘.*'.encode('utf-8')

if target in data:
    new_data = data.replace(target, replacement)
    out_path = r'C:\Users\baak_jun\Downloads\OnMomHome-공유용-v15-20260802\OnMomHome-Portable-Patched.exe'
    with open(out_path, 'wb') as f:
        f.write(new_data)
    print("Successfully patched executable!")
else:
    print("Target string not found in executable!")
