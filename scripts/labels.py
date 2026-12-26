# 이름표 규칙: 가까운 같은 공원은 하나로, 글꼴 묶음에 없는 글자는 보이지 않게
import collections,re,numpy as np
LOCAL=lambda o:0x4E00<=o<=0x9FFF or 0xAC00<=o<=0xD7A3     # 안드로이드 문서에 폰 글꼴로 그린다고 적힌 범위(한자, 한글)
LANG=('n','en','ja','zs','zt')
# 한 공원이 여러 조각이면(역삼공원 셋 등) 600m 안의 같은 이름은 가장 큰 것 하나만
def once(L):
    o=[];at=collections.defaultdict(list)
    for f in sorted(L,key=lambda f:-f[1]['_a']):
        q=at[f[1]['n']]
        if all(np.hypot((f[0].x-g.x)*88000,(f[0].y-g.y)*111000)>600 for g in q): q.append(f[0]); o.append(f)
    return o
# 모양이 같은 글자로 바꾸거나(㈜ → (주)), 안 보이는 글자는 지운다
SAME={0x321C:'(주)',0x318D:'·'}|{c:None for c in(0x200B,0x200C,0x200D,0x200E,0x200F,0xFEFF)}|{c:__import__('unicodedata').normalize('NFC',chr(c)) for c in range(0xF900,0xFB00)}
# 묶음에 조각이 없는 글자: 키릴, 베트남어, ♡, ˚, 홀로 쓴 한글 자모
NO=re.compile('[\u0100-\u1fff\u2600-\u27bf\u3130-\u318f]')
def clean(L,log=None):
    """그 말의 이름에 없는 글자가 있으면 그 말을 빼고, 한국어 칸은 다른 말로 채운다. 남는 이름이 없으면 이름표를 뺀다"""
    o=[]
    for g,p,z in L:
        q={k:(v.translate(SAME) if k in LANG and isinstance(v,str) else v) for k,v in p.items()}
        for k in LANG:
            if k in q and q[k] and NO.search(q[k]): del q[k]
        if not q.get('n'):
            v=next((q[k] for k in LANG[1:] if q.get(k)),None)
            if v: q={'n':v}|{k:w for k,w in q.items() if k!='n'}
            else: q=None
        if q!=p and log is not None: log.append((p,q))
        if q: o.append((g,q,z))
    return o
