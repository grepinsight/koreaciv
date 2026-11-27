import zipfile,io,csv,sys,collections,json
z=zipfile.ZipFile(sys.argv[1]); n=0; cat=collections.Counter(); big=collections.Counter(); sgg=set(); nocoord=0; first=None; samples=[]
names=collections.Counter()
for zi in z.infolist():
    if not zi.filename.endswith('.csv'): 
        try: print(zi.filename.encode('cp437').decode('cp949')); print(z.read(zi).decode('utf-8','replace')[:600])
        except Exception as e: print('txt',e)
        continue
    f=io.TextIOWrapper(z.open(zi),encoding='utf-8-sig',newline='')
    r=csv.reader(f); h=next(r)
    if first is None: first=h; print(len(h),h)
    ix={k:i for i,k in enumerate(h)}
    for row in r:
        n+=1
        if len(samples)<3: samples.append(row)
        big[row[ix['상권업종대분류명']]]+=1
        cat[(row[ix['상권업종중분류명']],row[ix['상권업종소분류명']])]+=1
        sgg.add((row[ix['시도명']],row[ix['시군구명']]))
        if not row[ix['경도']] or not row[ix['위도']]: nocoord+=1
        nm=row[ix['상호명']]
        for b in ('스타벅스','교촌','GS25','씨유','CU','세븐일레븐','메가엠지씨','이디야','올리브영','다이소','파리바게뜨','BBQ','비에이치씨','맘스터치','롯데리아'):
            if b in nm.upper() if b.isascii() else b in nm: names[b]+=1
print('rows',n,'no coordinates',nocoord,'distinct (시도,시군구)',len(sgg))
print('대분류',big.most_common())
for k in ['치킨','카페','편의점','입시·교과학원','PC방','노래방','약국','미용실','당구장','부동산 중개','한식','교습','학원','의원','세탁','헬스']:
    print(k,[(c,v) for c,v in cat.most_common() if k in c[1] or k in c[0]][:6])
print('brands',names.most_common())
for s in samples: print(s)
json.dump(sorted(sgg),open(sys.argv[2],'w'),ensure_ascii=False)
