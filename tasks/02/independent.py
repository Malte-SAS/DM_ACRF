import runpy,sqlite3
globals().update(runpy.run_path('clinical-crf-to-cdisc/tests/test_room02_questions.py'))
for case in ('conflict','interrupt','success'):
 db,sid,d,w,f=screened('R2X',[(i+'.docx',docx(i,'体重：___ '+u)) for i,u in zip('ABC',['kg','kg','cm' if case=='conflict' else 'kg'])])
 ids=[k for k,v in storage.load(db,sid).points.items() if v.UNIT]
 ids.sort(key=lambda k: storage.load(db,sid).points[k].UNIT!='kg')
 assert len(ids)==3
 if case=='interrupt':
  n=db.execute('select count(*) from review_history').fetchone()[0]
  db.execute(f"create temp trigger fail before insert on review_history when (select count(*) from review_history)>={n+2} begin select raise(abort,'audit_stop'); end")
 before=list(db.iterdump())
 try: actions.merge_group(db,sid,ids[0],ids[1:],'QC','test')
 except (ValueError,sqlite3.IntegrityError) as e:
  assert (case=='conflict' and '单位' in str(e)) or (case=='interrupt' and 'audit_stop' in str(e)),e
  assert before==list(db.iterdump()) and not db.in_transaction
  print(case,'PASS identical SQL dump')
 else:
  assert case=='success'
  p=storage.load(db,sid).points
  assert all(p[k].REVIEW_STATUS=='LINK:'+ids[0] for k in ids[1:]) and p[ids[0]].REVIEW_STATUS=='PENDING'
  print(case,'PASS two linked, retained pending')
db,sid,d,w,f=screened('R2Y',[(i+'.docx',docx(i,'体重：___ kg')) for i in 'ABCD'])
a,b,c,d=[k for k,v in storage.load(db,sid).points.items() if v.UNIT]
actions.merge_group(db,sid,c,[d],'QC','setup')
before=list(db.iterdump())
try: actions.merge_group(db,sid,a,[b,c],'QC','chain')
except ValueError as e:
 assert before==list(db.iterdump()) and not db.in_transaction
 print('chain PASS identical SQL dump',ascii(str(e)))
else: raise AssertionError()
