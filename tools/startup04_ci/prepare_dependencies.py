"""Install declared pinned Core/component test dependencies before isolation.

Only public distribution requirements from the selected Core defaults and their
manifest dependency closure are used. No Core or provider is started here.
"""
from importlib import metadata,util
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from packaging.requirements import Requirement

def requirements(root,core,defaults):
    assert set(defaults)=={'CORE_INTEGRATIONS','DEFAULT_INTEGRATIONS'}
    component=json.loads((root/'custom_components/fuel_prices_atlas/manifest.json').read_text())
    # Core default components also import Supervisor helper definitions on a
    # standalone host. Prepare their declared package, without configuring or
    # starting hassio or supplying any Supervisor endpoint/token.
    pending=set().union(*defaults.values(),component.get('dependencies',[]),{'sensor','hassio'})
    visited=set();pins=set(component.get('requirements',[]))
    while pending:
        domain=pending.pop()
        assert isinstance(domain,str) and re.fullmatch(r'[a-z][a-z0-9_]*',domain)
        if domain in visited:continue
        visited.add(domain)
        value=json.loads((core/'components'/domain/'manifest.json').read_text())
        assert value['domain']==domain
        pending.update(value.get('dependencies',[]))
        pins.update(value.get('requirements',[]))
    selected=[]
    for pin in sorted(pins):
        requirement=Requirement(pin)
        assert requirement.url is None and list(requirement.specifier) and all(s.operator=='==' and '*' not in s.version for s in requirement.specifier)
        if requirement.marker is None or requirement.marker.evaluate():selected.append(pin)
    return sorted(visited),selected

def main():
    assert metadata.version('homeassistant')=='2026.11.3'
    root=Path(__file__).resolve().parents[2]
    core=Path(next(iter(util.find_spec('homeassistant').submodule_search_locations)))
    # Use the pinned Core's real sets, including its platform-derived members.
    # Importing definitions creates no HA instance and starts no integration.
    from homeassistant.bootstrap import CORE_INTEGRATIONS,DEFAULT_INTEGRATIONS
    domains,pins=requirements(root,core,{'CORE_INTEGRATIONS':CORE_INTEGRATIONS,'DEFAULT_INTEGRATIONS':DEFAULT_INTEGRATIONS})
    print(json.dumps({'core':'2026.11.3','component_domains':domains,'public_requirements':pins}),flush=True)
    if pins:subprocess.run([sys.executable,'-m','pip','install',*pins],check=True)
    # Only this disposable rehearsal branch prepares the public released b5
    # component. Pin both the Git commit and every extracted component byte.
    commit='3e456db2e8389cba495298286f67b830837ce432'
    subprocess.run(['git','-C',str(root),'fetch','--no-tags','--depth=1',
        'https://github.com/LoznOz/fuel-prices-atlas.git',commit],check=True)
    assert subprocess.check_output(['git','-C',str(root),'rev-parse',commit+'^{commit}'],text=True).strip()==commit
    archive=subprocess.check_output(['git','-C',str(root),'archive',commit,'custom_components/fuel_prices_atlas'])
    fixture=root/'dist/b5-install-fixture';fixture.mkdir(parents=True,exist_ok=False)
    with tarfile.open(fileobj=BytesIO(archive),mode='r:') as source:
        source.extractall(fixture,filter='data')
    component=fixture/'custom_components/fuel_prices_atlas'
    rows={p.relative_to(component).as_posix():sha256(p.read_bytes()).hexdigest() for p in component.rglob('*') if p.is_file()}
    digest=sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert len(rows)==211 and digest=='4a577542fa1128489b1e0c98dddf29478836cef79f4fbd9aca3515dcca712eb7'
    print('Prepared exact public b5 component: 211 files; SHA-256 '+digest,flush=True)

if __name__=='__main__':main()
