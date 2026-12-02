"""Build the Dev63 V2 review from retained screenshots. No browser or FPA run."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import struct


REVISION = 'V2'
DEVICES = {'phone': ('Phone', 390, 844), 'ipad': ('iPad / tablet', 768, 1024),
           'desktop': ('Desktop PC', 1920, 1000)}
ENGINES = ('webkit', 'chromium')
# Stable keys are independent of screenshot filenames and review revisions.
# Last field: matching baseline suffix, or None if no equivalent capture exists.
SCREENS = [
 ('overview','Fuel Overview','search-overview','D62-UI-01, D62-UI-04, NAV-01, UI-R07','Top-right Exit and responsive results.','Check that Exit is easy to find, Home has no Back, and station cards fit.','Captured after paging; timestamps and text can vary.','search-overview'),
 ('overview-light','Fuel Overview · light','visual-states-light-overview','D62-QA-01, D62-UI-20','Theme-aware station colours.','Check price and station text contrast, borders and control visibility.','Light-theme fixture; no matching Dev62 capture.',None),
 ('overview-scaled','Fuel Overview · light and scaled','visual-states-scaled-overview','D62-QA-01, UI-R07','Check increased text size in light mode.','Look for clipping, collapsed labels or controls crossing the viewport.','Light theme and 20px root font in the fixture; no matching Dev62 capture.',None),
 ('find-sources','Find Fuel · source attribution','sources-sources','UI-R02, UI-R03, D62-UI-20','Retained source attribution and station-card treatment.','Check source labels, price readability and navigation arrows.','Synthetic mixed-source cache.','sources-sources'),
 ('find-edit','Find Fuel · Change Search','visual-states-search-editor','D62-UI-16, LOC-05','Search editing opens without automatically focusing a location selector.','Check fuel, radius and location controls can be found and understood.','Focus behaviour was tested offline; a still image cannot demonstrate keyboard flow.',None),
 ('station-details','Station Details','details-notices-details','D62-UI-13, D62-UI-20, DETAIL-01','Name, address, price and actions are easier to scan; source time and terms remain visible.','Check contrast, action order, Back and Exit.','Synthetic phone number; original 7-Eleven Lismore evidence was unavailable.','details-notices-details'),
 ('locations-map-origin','Locations · temporary origin','map-locations','D62-UI-11, D62-UI-12, LOC-03','Compact origin controls and an explicit temporary-location label.','Check the origin label matches the map selection and available controls are readable.','Synthetic map selection; physical GPS and Companion map remain open.','map-locations'),
 ('locations-favourites','Locations · saved and favourite origins','saved-place-origin-locations-favourites','D62-UI-10, D62-UI-11, D62-UI-12, LOC-04','Single-line Saved Places and deduplicated Favourite Station origins.','Check origin highlighting, row labels and edit/delete spacing.','Dev63 uses a distinct named-favourites fixture. No equivalent Dev62 state was retained.',None),
 ('saved-place-add','Saved Place · Add','saved-place-origin-saved-place-add','D62-UI-15, LOC-01, LOC-02','Native map wrapper keeps the unsaved place draft.','Check name, pin area and save/cancel controls fit together.','Map stub only; installed HA map and iPad Companion path remain unverified.',None),
 ('saved-place-edit','Saved Place · Edit','saved-place-origin-saved-place-edit','D62-UI-15, LOC-01','Existing name is retained while a draft pin moves.','Check that edit and cancel are clear and the footer is usable.','Map stub only; installed HA map and iPad Companion path remain unverified.',None),
 ('stats','Stats · overview','favourites-stats-stats','STATS-01, STATS-02, D62-UI-04','Default-open Favourites and Area Monitors with clear hierarchy.','Check heading consistency, expanded sections, and Back and Exit placement where visible.','Synthetic saved station and monitor results.','favourites-stats-stats'),
 ('favourite-history','Stats · Favourite History','favourites-stats-history','D62-UI-14, STATS-03','Explicit retention window, chart labels and accessible observation picker.','Check axis readability, gap marking and whether the observation is understandable.','After is scrolled to the chart with a point selected; Before opens the chart. Original November gaps could not be reconstructed.','favourites-stats-history'),
 ('fuel-extremes','Stats · Fuel Price Extremes','favourites-stats-extrema','D62-UI-02, D62-UI-03','One eligible Lowest and Highest; delayed winner carries an orange warning.','Count the extrema cards and check the delay is easy to distinguish.','After is scrolled to the section. Runs use synthetic eligible prices and capture times can differ.','favourites-stats-extrema'),
 ('api-activity','Stats · Provider API Activity','settings-locations-activity','D62-UI-21, D62-UI-22','Three retained summary metrics and compact activity presentation.','Check the metric labels, spacing, Help and operations access.','Zero-activity fixture; After is scrolled to the metrics and Before is less tightly framed.','settings-locations-activity'),
 ('settings','Settings · overview','settings-locations-settings','D62-UI-04, D62-UI-08, UI-R05','Consistent hierarchy and one Back.','Check the category list is easy to scan and there are no duplicate actions.','Review fixtures use administrator access.','settings-locations-settings'),
 ('backup-preview','Settings · Backup & Restore','settings-locations-settings-backup-preview','D62-UI-05, D62-UI-06, D62-UI-07, BACKUP-01','Separate download and restore areas with explicit preview and confirmation.','Check the included/excluded copy and that Preview and Apply are distinct.','Synthetic YAML fixture; image alone does not verify persistence or physical restore.','settings-locations-settings-backup-preview'),
 ('appearance','Settings · Appearance and Display','visual-states-appearance-controls','D62-UI-17, D62-UI-20','Grouped colour controls with a text fallback in engines without a native picker.','Check labels, swatches or full hex text, reset controls and wrapping.','No exact Dev62 capture of this collapsed state. The expanded comparison is separate.',None),
 ('section-colours','Settings · expanded Section Colours','settings-locations-appearance','D62-UI-17, D62-UI-20, UI-R06','Section colours remain separate from base and jurisdiction settings.','Check grouping, reset access and readable contrast.','Both journeys expand Section Colours; scroll and native control appearance can differ.','settings-locations-appearance'),
 ('navigation-preferences','Settings · Navigation Preferences','visual-states-navigation-preferences','D62-UI-19, NAV-03','Concise selector, save action and contextual Help.','Check there is one Back and the primary controls are easy to find.','Actual iOS and Android app handoff remains unverified.',None),
 ('api-request-limits','Manage Sources · API Request Limits','request-safety-request-limits','D62-UI-18, D62-API-01, D62-API-02','Personal limits and warnings alongside the original local ceiling.','Check whether the local ceiling, used/remaining counts and unknown provider quota are clearly distinguished.','Synthetic provider usage; physical notifications and external quotas remain unverified.',None),
]

# Differences introduced by the harness, rather than by the UI under review.
CAPTURE_VARIATIONS = {
    'overview': 'Station prices, cache-age text and any runtime clock text are fixture values. Compare placement and density, not the values themselves.',
    'find-sources': 'View the source attribution layout and card styling. Station names, prices, ages and the selected data source are fixture content.',
    'station-details': 'The station, contact details and timestamps are fixture values. Compare their presentation and action order; any changed number is not evidence of a production data change.',
    'locations-map-origin': 'The temporary pin and its resulting origin text are set by the script. Compare the controls and how the selected origin is labelled.',
    'stats': 'The saved station, prices and monitor results are fixture content. Compare section order, open/closed state and headings.',
    'favourite-history': 'Scroll position, the selected observation and date/price values differ. Review chart controls, axis styling and the observation display. A selected point or changed value alone is not a visual change.',
    'fuel-extremes': 'Scroll and clock text can differ. Compare the number of rendered price roles and the delay warning. Specific station or price values are fixture inputs.',
    'api-activity': 'After scrolls to the metrics; items above the viewport did not necessarily disappear. Counts and empty-state content depend on fixture records.',
    'settings': 'Compare the category list and navigation. Ignore build label, focus or transient status text tied to the captured step.',
    'backup-preview': 'The selected filename and preview payload are fixture inputs. Compare labels, action placement and the distinction between Backup, Preview and Apply.',
    'section-colours': 'Compare grouping and the reset action. Scroll, input focus and selected colours can vary with the captured interaction.',
}


def load(path):
    return json.loads(path.read_bytes())


def evidence(folder, engine, count):
    summary = load(folder / 'ui-summary.json')
    assert summary['engine'] == engine and summary['outcome'] == 'PASS', folder
    assert summary['external_requests'] == 0
    profiles = {p['name']: p['journeys'] for p in summary['profiles']}
    assert set(profiles) == set(DEVICES)
    assert all(len(j) == count and all(x['outcome'] == 'PASS' for x in j) for j in profiles.values())
    return summary


def image(source, dest, dimensions, item, engine, side, summary, refresh):
    raw = source.read_bytes()
    assert raw[:8] == b'\x89PNG\r\n\x1a\n' and raw[12:16] == b'IHDR', source
    assert struct.unpack('>II', raw[16:24]) == dimensions, source
    path = f'images/{item}-{engine}-{side}.png'
    if refresh:
        assert (dest / path).read_bytes() == raw, path
    else:
        (dest / path).write_bytes(raw)
    return dict(path=path, sha256=sha256(raw).hexdigest(), file=source.name,
                run=summary['run_id'], build=summary['version'])


def build(repo, dest, refresh=False):
    root = repo / 'tools/fpa_dev63/evidence/review-06'
    prior = repo.with_name('fpa-dev62') / 'tools/fpa_dev62/evidence/ui'
    prior_run = '20261118T125558544'
    origins = {}
    for engine in ENGINES:
        before = prior / engine / prior_run
        after_top = root / engine
        after = after_top / load(after_top / 'ui-summary.json')['run_id']
        origins[engine] = before, evidence(before, engine, 6), after, evidence(after, engine, 9)
        for name, digest in origins[engine][3]['source_sha256'].items():
            assert sha256((repo / 'custom_components/fuel_prices_au' / name).read_bytes()).hexdigest() == digest, name
    if not refresh:
        dest.mkdir(parents=True, exist_ok=False)
        (dest / 'images').mkdir()
    sections, entries = [], []
    for device, (title, width, height) in DEVICES.items():
        cards = []
        for key, name, after_file, req, change, criterion, limits, before_file in SCREENS:
            item = f'{device}.{key}'
            pairs = {}
            for engine, (before, bs, after, af) in origins.items():
                render = lambda path, side, summary: image(path, dest, (width, height), item, engine, side, summary, refresh)
                previous = render(before / f'{device}-{before_file}.png', 'before', bs) if before_file else None
                current = render(after / f'{device}-{after_file}.png', 'after', af)
                pairs[engine] = dict(before=previous, after=current)
            comparison = ('Same screen; account for capture differences' if before_file else 'After only; judge against the criteria')
            variation = (CAPTURE_VARIATIONS[key] if before_file else 'Only this Dev63 state was captured comparably. The image shows the current layout, but it cannot establish what changed from Dev62.')
            entries.append(dict(id=item, screen_id=key, device=device, requirements=req.split(', '),
                                dimensions=[width,height], captures=pairs, comparison=comparison,
                                visual_intent=change, criteria=criterion, capture_variations=variation, limitations=limits))
            figures = []
            for engine, pair in pairs.items():
                panels = []
                for side, record in pair.items():
                    label = 'Dev62 Before' if side == 'before' else 'Dev63 After'
                    if record:
                        url = record['path']
                        alt = escape(f'{device}: {name}, {label}, {engine}', quote=True)
                        content = f'<a href="{url}" target="_blank" rel="noopener" class="zoom"><img src="{url}" alt="{alt}" width="{width}" height="{height}" loading="lazy"><span>Open full resolution</span></a>'
                    else:
                        content = '<p class="unavailable">Before unavailable. No matching screenshot was retained.</p>'
                    panels.append(f'<figure><figcaption>{label}</figcaption>{content}</figure>')
                figures.append(f'<div class="pair" data-engine="{engine}"{" hidden" if engine != ENGINES[0] else ""}>{"".join(panels)}</div>')
            theme = 'Light, 20px root text' if key == 'overview-scaled' else 'Light' if key == 'overview-light' else 'Dark'
            cards.append(f'''<details class="item" id="{item}">
<summary><span>{escape(name)}</span><small>{item} · <span class="state">Unreviewed</span></small></summary>
<div class="body"><p class="meta">{escape(req)} · {width} × {height} · {theme} · synthetic data</p>
<p><strong>Visual intent</strong> {escape(change)}</p><p><strong>Check</strong> {escape(criterion)}</p>
<p class="capture"><strong>{escape(comparison)}.</strong> {escape(variation)}</p>
<p class="limit"><strong>Evidence limits</strong> {escape(limits)}</p>{''.join(figures)}
<div class="feedback"><label>Decision<select data-role="decision"><option value="">Unreviewed</option><option>Approved</option><option>Changes Required</option><option>Cannot Verify</option></select></label>
<label>Feedback<textarea data-role="comment" rows="3" placeholder="Describe the issue and browser engine if relevant."></textarea></label></div></div></details>''')
        sections.append(f'<section id="{device}"><h2>{title}</h2><p class="meta">{width} × {height} · {len(cards)} review items</p>{"".join(cards)}</section>')
    manifest = dict(schema='fpa.visual-review.v1', revision=REVISION, after_build=origins['webkit'][3]['version'],
                    before_build=origins['webkit'][1]['version'], items=entries)
    (dest / 'review-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
    template = Path(__file__).with_name('review-template.html').read_text(encoding='utf-8')
    html = template.replace('%%REVISION%%', REVISION).replace('%%BUILD%%', manifest['after_build']).replace('%%SECTIONS%%', '\n'.join(sections))
    (dest / 'DEV63_UI_REVIEW.html').write_text(html, encoding='utf-8')
    print(f'{len(entries)} review items; {len(list((dest / "images").iterdir()))} full-resolution PNGs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--refresh-unissued-html', action='store_true', help='Regenerate unissued HTML only after all existing PNG bytes are verified')
    args = parser.parse_args()
    build(args.repo.resolve(), args.destination.resolve(), args.refresh_unissued_html)
