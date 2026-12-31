import json,glob,copy
from crf.contracts.validate import validate
from crf.contracts.migrate import from_snapshot,to_snapshot
base=json.load(open(glob.glob('tasks/03/evidence/scenarios/scenario-03*/02*')[0],encoding='utf8'))
for case in ['version','duplicate','decision','missing_scene']:
 d=copy.deepcopy(base)
 try:
  if case=='version': d['frozen_ref']['version']=999999
  if case=='duplicate': d['links'].append(d['links'][0])
  if case=='missing_scene': d['links'][0]['scene_id']='missing'
  if case=='decision':
   k=next(k for k,p in d['points'].items() if not p['mappings'])
   d['points'][k].update(submission_status='NOT_SUBMITTED',submission_decision=dict(status='NOT_SUBMITTED',actor='DM',reason='synthetic',rule_ref=d['rules'][0]['rule_id']))
  validate(d)
  print(case,'accepted')
  if case=='decision':
   v=to_snapshot(d)
   print('decision exported',v['points'][k].get('submission_decision'))
   validate(from_snapshot(v))
 except Exception as e: print(case,type(e).__name__,str(e)[:250])

d=copy.deepcopy(base)
events=copy.deepcopy(d['frozen_events'])
print('empty',validate(d,frozen_events=[])['status'])
print('external',validate(d,frozen_events=events)['status'])
d['frozen_ref']['version']=d['frozen_events'][0]['version']=999999
print('changed pair embedded',validate(d)['status'])
try: validate(d,frozen_events=events)
except Exception as e: print('external mismatch',str(e).split(':')[0])
else: raise AssertionError()
try: print('other study',validate(base,frozen_events=[dict(events[0],study='OTHER')])['status'])
except Exception as e: print('other study rejected',type(e).__name__)
