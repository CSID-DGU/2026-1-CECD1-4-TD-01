target = r'(?<![가-힣])마음\s*아(?![가-힣])'.encode('utf-8')
print("Target length:", len(target))

cands = [
    r'마음아|마으마|맘아|바다|맘.*',
    r'마음아|마으마|맘아|바다|마마',
    r'마음아|마으마|맘아|마마|바.',
]
for c in cands:
    print(len(c.encode('utf-8')), c)
