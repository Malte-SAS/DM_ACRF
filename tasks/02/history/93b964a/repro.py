import runpy
globals().update(runpy.run_path('clinical-crf-to-cdisc/tests/test_room02_questions.py'))
db,sid,d,w,f=screened('R2X',[(i+'.docx',docx(i,'体重：___ '+u)) for i,u in zip('ABC',['kg','kg','cm'])])
ids=[k for k,v in storage.load(db,sid).points.items() if v.UNIT]
print([(k,v.UNIT) for k,v in storage.load(db,sid).points.items()])
ids.sort(key=lambda k: storage.load(db,sid).points[k].UNIT!='kg')
try: actions.merge_group(db,sid,ids[0],ids[1:],'QC','test')
except Exception as e: print(e)
print([(k,v.REVIEW_STATUS) for k,v in storage.load(db,sid).points.items()])
print([(c['conflicts'],c['actions']) for c in pending_cards(d,w)])
