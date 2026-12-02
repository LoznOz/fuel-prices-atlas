"""Compare the owner-reviewed Dev63 V1 renders with the Dev63 V2 corrections."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import shutil

from build_review import DEVICES, ENGINES, evidence, image, load

CORRECTIONS = {
 'overview':('Plain-text Exit in a compact, centred target. Secondary-view Back sits to its left.','Check the shared header in Overview and Find Fuel.'),
 'find-sources':('Compact Back/Exit. One Attributions disclosure and unboxed, visible mandatory source text.','Check the two navigation actions and that source terms remain accessible with required notices visible.'),
 'find-edit':('Fuel and distance fields use the same configurable colours as the search summary.','Compare selected fuel and radius colours across the summary and form.'),
 'station-details':('Short Prices timestamp, expandable Station Source Details & Diagnostics, and Source terms at the bottom.','Check the date remains easy to read and source time is explicitly unverified when its timezone is unknown.'),
 'locations-map-origin':('Favourite station count, plain-language empty state and location guidance under Help.','Check the empty state, next action and current origin. Saved Places uses an actual count because ordinary place creation has no cap.'),
 'locations-favourites':('Plural Favourite stations heading with count and distinct saved station locations.','Check names, list rows and the distinction between saved favourites and unique locations.'),
 'stats':('Compact spacing, uniform disclosure markers, Favourites - Price History, and Local Price Monitor Results.','Check hierarchy and spacing. Local Price Monitor Results still shows current cheapest and nearest results.'),
 'favourite-history':('A closed Details disclosure contains the observation controls and retention information.','Check the graph stays uncluttered; selecting a point or opening Details reveals the stored observation.'),
 'fuel-extremes':('Bold, left-aligned Fuel: and Area: labels.','Check the labels, then compare the Lowest and Highest result blocks.'),
 'api-activity':('Each request and HTTP outcome metric has its own line with sentence-style labels.','Check that each metric remains distinct and readable.'),
 'settings':('Help gates the description, Navigation Preferences follows Favourites, Backup & Restore matches other sections, and credential setup sits at the bottom of Manage Sources.','Check the order, closed Help and right-side category affordances.'),
 'backup-preview':('Yellow YAML save action, readable change preview, ordered Preview/Apply/Cancel controls, red Apply and explicit overwrite confirmation.','Check review legibility and Help. Cancel clears only the pending preview. The success message explains how to load the new settings.'),
 'appearance':('Smaller checkbox in a labelled touch row.','Inspect alignment and proportion beside the wording.'),
 'section-colours':('Each section has a label, colour field and Default action on its own row.','Check consistency with the preceding appearance controls.'),
 'navigation-preferences':('Help is right-aligned on the title row. The selection and Save have separate space.','Check one selector arrow, clear spacing and a reachable Help affordance.'),
 'api-request-limits':('Removed the surplus top margin above the provider heading.','Check VIC and the first metric sit close together without crowding.'),
}

def main(repo, feedback, phase, dest):
    review = repo/'tools/fpa_dev63/evidence/structured-review'
    baseline = review/'V1'
    original = load(baseline/'review-manifest.json')
    owner = load(feedback)
    assert owner['schema']=='fpa.visual-feedback.v1' and owner['review_revision']=='V1' and owner['build']==original['after_build']
    assert {i['id'] for i in original['items']}=={i['id'] for i in owner['items']} and len(owner['items'])==len(original['items'])
    phone = {i['screen_id']:i for i in owner['items'] if i['device']=='phone'}
    requested = {i['screen_id'] for i in phone.values() if i['decision']=='Changes Required' or (i['comment'] and not i['decision'])}
    assert requested == CORRECTIONS.keys(), requested ^ CORRECTIONS.keys()
    dest.mkdir(parents=True,exist_ok=False); (dest/'images').mkdir()
    runs = {}
    for engine in ENGINES:
        top = repo/'tools/fpa_dev63/evidence'/phase/engine
        folder = top/load(top/'ui-summary.json')['run_id']; run=evidence(folder,engine,9)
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
                group.append(f'<div class="pair" data-engine="{engine}"{" hidden" if engine!=ENGINES[0] else ""}>{figure("Dev63 V1",before_url)}{figure("Dev63 V2",current["path"])}</div>')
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
<details><summary>Original Phone feedback · phone.{key}</summary><p>{comment}</p></details>
<p class="capture">Compare the layout and controls. Ignore fixture names, prices, times and incidental scroll or selection changes unless the change description identifies that state as the subject of review.</p>
<p class="limit">{escape(entry['limitations'])}</p>{''.join(group)}{review_fields}</div></details>''')
            items.append({**entry,'captures':pairs,'owner_review':active,'v1_feedback_id':old['id']})
        scope='Owner review' if device=='phone' else 'Responsive evidence. No separate owner decision requested.'
        blocks.append(f'<section id="{device}"><h2>{title}</h2><p class="meta">{scope}</p>{"".join(cards)}</section>')
    current=runs['webkit'][1]['version']
    (dest/'review-manifest.json').write_text(json.dumps({'schema':'fpa.visual-review.v1','revision':'V2','before_build':owner['build'],'after_build':current,'owner_scope':'phone','items':items},indent=2)+'\n',encoding='utf-8')
    template=(repo/'tools/visual_review/review-template.html').read_text(encoding='utf-8')
    begin=template.index('  <p class="note">'); end=template.index('</p>',begin)+len('</p>')
    template=template[:begin]+'''  <p class="note">Review the changed Phone screens. The iPad and desktop comparisons demonstrate responsive implementation and require no separate decision. Before and After use retained Dev63 V1 and V2 captures in the same engine. Earlier approvals of light and scaled Overview and Saved Place Add/Edit carry forward, with their shared navigation treatment covered by the Overview correction. The physical Companion map remains open.</p>'''+template[end:]
    template=template.replace("const cards = [...document.querySelectorAll('.item')];","const cards = [...document.querySelectorAll('.item[data-owner-review]')];").replace('Choose a decision for each device and screen you review.','Choose a decision for each changed Phone screen.').replace("![revision,'V1'].includes(data.review_revision)","data.review_revision !== revision")
    html=template.replace('%%REVISION%%','V2').replace('%%BUILD%%',current).replace('%%SECTIONS%%','\n'.join(blocks))
    (dest/'DEV63_UI_REVIEW.html').write_text(html,encoding='utf-8')
    print(f'{len(requested)} Phone decisions and {len(items)-len(requested)} cross-device reference items')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo',type=Path);parser.add_argument('feedback',type=Path);parser.add_argument('phase');parser.add_argument('dest',type=Path)
    args=parser.parse_args();main(args.repo.resolve(),args.feedback.resolve(),args.phase,args.dest.resolve())
