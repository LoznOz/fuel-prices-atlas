"""Compare the owner-reviewed Dev63 V2 renders with the Dev63 V3 corrections."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from build_review import DEVICES, ENGINES, evidence, image, load

CORRECTIONS = {
 'station-details':('Show the source address with known state and Australia, then the supplied phone, directly under the station name. Identify a supported time-zone inference.', 'Check address and phone order and the time-zone label. Missing source details stay explicit; the displayed provider clock is not shifted.'),
 'locations-favourites':('Count the two displayed station locations in the heading and remove the explanatory count line.', 'The heading count should match the two rows. The saved favourite slots are managed separately.'),
 'stats':('Rename the section Favourites and add a small gap after the cards and local monitor results.', 'Check separation before Add Favourite and Manage Favourites, and below the Cheapest and Nearest cards.'),
 'favourite-history':('Apply the same shared Stats spacing above the history chart.', 'Check the cards and action row have breathing room. The history filter, chart and Details disclosure continue to work.'),
 'fuel-extremes':('Explain the 24-hour delay, put the red delayed label below the price and leave space before Show Prices.', 'Check that the red delay label stays clear of the price and directions icon, and that there is a gap below Lowest and Highest. Show Prices still applies the selected Fuel and Area.'),
 'api-activity':('Use the same typeface, size, weight, line height and colour for labels and values.', 'Compare both columns of text while keeping every API and HTTP tally on its own line.'),
}

def main(repo, feedback, phase, dest):
    review = repo/'tools/fpa_dev63/evidence/structured-review'
    baseline = review/'V2-phone-feedback'
    original = load(baseline/'review-manifest.json')
    owner = load(feedback)
    assert owner['schema']=='fpa.visual-feedback.v1' and owner['review_revision']=='V2' and owner['build']==original['after_build']
    assert {i['id'] for i in original['items'] if i['owner_review']}=={i['id'] for i in owner['items']} and len(owner['items'])==len({i['id'] for i in owner['items']})
    phone = {i['screen_id']:i for i in owner['items'] if i['device']=='phone'}
    requested = {i['screen_id'] for i in phone.values() if i['decision']=='Changes Required' or (i['comment'] and not i['decision'])}
    assert requested == CORRECTIONS.keys(), requested ^ CORRECTIONS.keys()
    dest.mkdir(parents=True,exist_ok=False); (dest/'images').mkdir()
    runs = {}
    for engine in ENGINES:
        top = repo/'tools/fpa_dev63/evidence'/phase/engine
        folder = top/load(top/'ui-summary.json')['run_id']; run=evidence(folder,engine,5)
        for name,digest in run['source_sha256'].items():
            assert sha256((repo/'custom_components/fuel_prices_au'/name).read_bytes()).hexdigest()==digest, name
        runs[engine]=(folder,run)
    blocks=[]; items=[]
    for device,(title,width,height) in DEVICES.items():
        cards=[]
        for entry in original['items']:
            key=entry['screen_id']; id=entry['id']
            if entry['device']!=device or key not in CORRECTIONS:continue
            active=device=='phone'; group=[]; pairs={}
            for engine,(folder,run) in runs.items():
                before=entry['captures'][engine]['after']
                raw=(baseline/before['path']).read_bytes()
                assert sha256(raw).hexdigest()==before['sha256']
                before_url=f'images/{id}-{engine}-before.png'; (dest/before_url).write_bytes(raw)
                current=image(folder/before['file'],dest,(width,height),id,engine,'after',run,False)
                pairs[engine]={'before':{**before,'path':before_url},'after':current}
                def figure(label,url):
                    return f'<figure><figcaption>{label}</figcaption><a class="zoom" href="{url}" target="_blank" rel="noopener"><img src="{url}" alt="{id} {label}, {engine}" width="{width}" height="{height}" loading="lazy"><span>Open full resolution</span></a></figure>'
                group.append(f'<div class="pair" data-engine="{engine}"{" hidden" if engine!=ENGINES[0] else ""}>{figure("Dev63 V2",before_url)}{figure("Dev63 V3",current["path"])}</div>')
            changes,criteria=CORRECTIONS[key]; old=phone[key]
            review_fields=''
            if active:
                review_fields='''<div class="feedback"><label>Decision<select data-role="decision"><option value="">Unreviewed</option><option>Approved</option><option>Changes Required</option><option>Cannot Verify</option></select></label><label>Feedback<textarea data-role="comment" rows="3"></textarea></label></div>'''
            comment=escape(old['comment']).replace('\n','<br>')
            state='<span class="state">Unreviewed</span>' if active else 'Responsive verification only'
            cards.append(f'''<details class="item" id="{id}"{' data-owner-review' if active else ''}>
<summary><span>{escape(key.replace('-',' ').capitalize())}</span><small>{id} · {state}</small></summary>
<div class="body"><p class="meta">{escape(', '.join(entry['requirements']))} · {width} × {height}</p>
<p><strong>Correction</strong> {escape(changes)}</p><p><strong>Check</strong> {escape(criteria)}</p>
<details><summary>Original V2 Phone feedback · phone.{key}</summary><p>{comment}</p></details>
<p class="capture">Compare the layout and controls. Ignore fixture names, prices, times and incidental scroll or selection changes unless the change description identifies that state as the subject of review.</p>
<p class="limit">{escape(entry['limitations'])}</p>{''.join(group)}{review_fields}</div></details>''')
            items.append({**entry,'captures':pairs,'owner_review':active,'v2_feedback_id':old['id']})
        scope='Owner review' if device=='phone' else 'Responsive evidence. No separate owner decision requested.'
        blocks.append(f'<section id="{device}"><h2>{title}</h2><p class="meta">{scope}</p>{"".join(cards)}</section>')
    current=runs['webkit'][1]['version']
    (dest/'review-manifest.json').write_text(json.dumps({'schema':'fpa.visual-review.v1','revision':'V3','before_build':owner['build'],'after_build':current,'owner_scope':'phone','items':items},indent=2)+'\n',encoding='utf-8')
    template=(repo/'tools/visual_review/review-template.html').read_text(encoding='utf-8')
    begin=template.index('  <p class="note">'); end=template.index('</p>',begin)+len('</p>')
    template=template[:begin]+'''  <p class="note">Review the changed Phone screens. The iPad and desktop comparisons demonstrate responsive implementation and require no separate decision. Before and After use Dev63 V2 and V3 captures in the same engine. Previously approved screens carry forward and the two unreviewed items retain their requirements. The physical Companion map remains open.</p>'''+template[end:]
    template=template.replace("const cards = [...document.querySelectorAll('.item')];","const cards = [...document.querySelectorAll('.item[data-owner-review]')];").replace('Choose a decision for each device and screen you review.','Choose a decision for each changed Phone screen.').replace("![revision,'V1'].includes(data.review_revision)","data.review_revision !== revision")
    html=template.replace('%%REVISION%%','V3').replace('%%BUILD%%',current).replace('%%SECTIONS%%','\n'.join(blocks))
    (dest/'DEV63_UI_REVIEW.html').write_text(html,encoding='utf-8')
    print(f'{len(requested)} Phone decisions and {len(items)-len(requested)} cross-device reference items')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo',type=Path);parser.add_argument('feedback',type=Path);parser.add_argument('phase');parser.add_argument('dest',type=Path)
    args=parser.parse_args();main(args.repo.resolve(),args.feedback.resolve(),args.phase,args.dest.resolve())
