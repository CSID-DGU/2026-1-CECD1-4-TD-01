target = r'(?<![가-힣])마음\s*아(?![가-힣])'.encode('utf-8')
print("Target length:", len(target))
candidate = r'마\s*음\s*아|마\s*으\s*마|맘\s*아|바\s*다'
print("Candidate length:", len(candidate.encode('utf-8')))
