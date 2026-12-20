"""Write the results section of the README from the result files, so that no number is typed by hand."""
import json,re
from pathlib import Path
R=Path(__file__).resolve().parents[1]; rd=lambda n: json.loads((R/'docs'/n).read_text(encoding='utf-8')) if (R/'docs'/n).exists() else None
v,m,c,l=rd('vision_eval.json'),rd('month_eval.json'),rd('verifier_eval.json'),rd('latency.json'); o=['## Results','']
pct=lambda x:f'{x*100:.1f} %'; ci=lambda q:f'({q[0]*100:.0f} to {q[1]*100:.0f})'
if v:
    ft,b=v['models'].values(); z=ft['queue_zone']; w=z['two_or_more']; zb=b['queue_zone']; wb=zb['two_or_more']
    o+=[f"**Seeing trucks, real images.** {ft['images']} images from {ft['clips']} clips, recorded on two days the detector was not trained on. Same site and cameras as in training. Brackets: 95 % interval, resampled by clip.",'','| Class | Objects | Precision | Recall | Precision, not fine-tuned | Recall, not fine-tuned |','|---|---:|---:|---:|---:|---:|']
    for k,n in (('truck','truck'),('car','car'),('machine','heavy machine')):
        o.append(f"| {n} | {ft[k]['objects']} | {pct(ft[k]['precision'])} {ci(ft[k]['precision_ci'])} | {pct(ft[k]['recall'])} {ci(ft[k]['recall_ci'])} | "+(f"{pct(b[k]['precision'])} | {pct(b[k]['recall'])} |" if k in b else 'no such class | no such class |'))
    o+=['',f"The agents use the truck count in the queue zone. It was exactly right in {pct(z['exact_count'])} of {z['frames']} frames. Of {w['true']} frames with two or more trucks, {w['found']} were found, with {w['false_alarms']} false alarms. Without fine-tuning the count was right in {pct(zb['exact_count'])}, with {wb['found']} found and {wb['false_alarms']} false alarms. So fine-tuning helped much with boxes and only a little with the count.",'']
p,d=m['per_day'],m['twin_minus_phone_ahead']
o+=[f"**Rescheduling, simulated.** {m['days']} invented days, {m['trucks']} trucks, the same trucks and delays for all three. \"Phoning\" means the gate sends the next truck to the holding area when one is already waiting. These numbers compare rules on an invented site. They are not savings on a real one.",'','| Average per day | First come, first served | Phoning | Site Gate Twin | Difference to phoning (95 %) |','|---|---:|---:|---:|---:|']
for n,k in (('Waiting on the street, min','street_wait_min'),('Crosswalk blocked, min','crosswalk_blocked_min'),('Sidewalk narrowed at bay C, min','sidewalk_narrowed_min'),('Trucks sent to the holding area','held'),('Extra driving to the holding area, min','holding_drives_min'),('Mean delay per truck, min','delay_min'),('Crane idle between lifts, min','crane_idle_min')):
    o.append(f"| {n} | {p['first_come'][k]} | {p['phone_ahead'][k]} | {p['site_gate_twin'][k]} | {d[k][0]:+} ({d[k][1]} to {d[k][2]}) |")
o+=['','Less waiting on the street is paid for with more driving and more use of the bay that narrows the sidewalk.','',f"**Verifier.** {c['broken_plans']} plans were broken on purpose, half of them by the smallest step over a limit. It caught {c['caught']} and refused {c['good_plans_refused']} of {c['good_plans']} good plans. This tests the code of the written rules. It cannot show a rule that nobody wrote down.",'']
if l: o+=[f"**Time.** {l['runs']} full runs with the model took {l['median_s']} s (median) from opening the case to a plan waiting for approval, {l['max_s']} s at most, for about ${l['usd_per_run']} each. On written rules it takes {l['rule_median_s']} s.",'']
f=R/'README.md'; s=f.read_text(encoding='utf-8'); s=re.sub(r'<!-- results -->.*?(?=\n## Limits)|## Results\n.*?(?=\n## Limits)',lambda _:'\n'.join(o).rstrip()+'\n',s,flags=re.S); f.write_text(s,encoding='utf-8',newline='\n'); print('\n'.join(o))
