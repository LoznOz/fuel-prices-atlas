from hashlib import sha256
import json
from types import SimpleNamespace
import pytest
from tools.visual_review import help_review as help
from tools.visual_review import fpa_ui_review as api


def setup_review(tmp_path,text='First paragraph\n\n- A list item'):
    item=dict(id='screen.find',title='Find fuel',before='Previous wording',after=text,
              digest=sha256(text.encode()).hexdigest(),captures={})
    api.atomic_json(tmp_path/'help-manifest.json',{'items':{item['id']:item},'limitations':[]})
    return item,dict(revision='Dev73',after={'version':'0.2.0b3.dev73+consolidated1'})


def test_independent_proposal_roundtrip_and_concurrent_save(tmp_path):
    item,manifest=setup_review(tmp_path)
    history=tmp_path/'help-decisions.json'
    proposal='# Heading\n\nA paragraph.\n\n- First\n- Second'
    payload=dict(id=item['id'],digest=item['digest'],decision='Changes required',comment='Clarify recovery',proposed=proposal,previous_event=None)
    event=help.save(manifest,tmp_path,history,payload,api)
    assert api.read_history(history)[0]['proposed']==proposal
    assert not (tmp_path/'decisions.json').exists()
    with pytest.raises(ValueError,match='another tab'):
        help.save(manifest,tmp_path,history,payload,api)
    assert len(api.read_history(history))==1
    changed,_=setup_review(tmp_path,'Updated implementation')
    with pytest.raises(ValueError,match='changed'):
        help.save(manifest,tmp_path,history,payload,api)
    assert api.read_history(history)[0]['digest']!=changed['digest']


def test_help_source_digest_and_safe_rendering(tmp_path):
    item,manifest=setup_review(tmp_path,'</script><script>alert(1)</script>')
    rendered=help.render(manifest,tmp_path,'authored-token').decode()
    assert '</script><script>alert(1)</script>' not in rendered
    assert '\\u003c/script>' in rendered
    inventory=help.inventory(tmp_path)
    assert 'Previous implementation' in inventory['items'][item['id']]['diff']
    raw=json.loads((tmp_path/'help-manifest.json').read_text())
    raw['items'][item['id']]['after']='Unverified edit'
    api.atomic_json(tmp_path/'help-manifest.json',raw)
    with pytest.raises(ValueError,match='digest'):
        help.inventory(tmp_path)


def test_help_http_routes_and_proposal_save_when_imported(tmp_path,monkeypatch):
    """Exercise the real handler, including imports and image/export routes."""
    import queue
    import re
    import threading
    from urllib.request import ProxyHandler, Request, build_opener
    run=tmp_path/'runs'/'Dev73';run.mkdir(parents=True)
    unicode_text='Help '+chr(183)+' '+chr(215)+' '+chr(8217)+' Caf'+chr(233)+' '+chr(20013)
    item,manifest=setup_review(run,unicode_text)
    manifest['items']={}
    api.atomic_json(run/'review-manifest.json',manifest)
    raw=b'authored-image-bytes';(run/'help.png').write_bytes(raw)
    inventory=help.inventory(run)
    inventory['items'][item['id']]['captures']={'phone':{'after':{'path':'help.png','sha256':sha256(raw).hexdigest()}}}
    api.atomic_json(run/'help-manifest.json',inventory)
    ready=queue.Queue()
    class Server(api.ReviewServer):
        def serve_forever(self):
            ready.put(self)
            return super().serve_forever()
    monkeypatch.setattr(api,'ReviewServer',Server)
    thread=threading.Thread(target=api.serve,args=(run,tmp_path/'decisions.json',0,False),daemon=True)
    thread.start();server=ready.get(timeout=5)
    base='http://127.0.0.1:'+str(server.server_port)
    opener=build_opener(ProxyHandler({}))
    try:
        page=opener.open(base+'/help').read().decode()
        data=json.loads(re.search(r'const DATA=(.*?);\n',page).group(1))
        assert data['manifest']['items'][item['id']]['after']==item['after']
        assert json.load(opener.open(base+'/help-history.json'))==[]
        assert opener.open(base+'/help.png').read()==raw
        payload=dict(id=item['id'],digest=item['digest'],decision='Changes required',comment='HTTP '+unicode_text,proposed='# '+unicode_text+'\n\n- Retained list',previous_event=None)
        request=Request(base+'/help-decision',json.dumps(payload,ensure_ascii=False).encode('utf-8'),headers={'Content-Type':'application/json; charset=utf-8','X-FPA-Review':data['token'],'Origin':base})
        assert json.load(opener.open(request))['proposed']==payload['proposed']
        exported=json.load(opener.open(base+'/help-feedback.json'))
        assert exported['decisions'][0]['proposed']==payload['proposed']
        assert not (tmp_path/'decisions.json').exists()
    finally:
        server.shutdown();thread.join(timeout=5)
    assert not thread.is_alive()
