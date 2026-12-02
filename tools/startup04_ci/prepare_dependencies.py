"""Install declared pinned Core/component test dependencies before isolation.

Only public distribution requirements from the selected Core defaults and their
manifest dependency closure are used. No Core or provider is started here.
"""
from importlib import metadata,util
import json
from pathlib import Path
import re
import subprocess
import sys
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

if __name__=='__main__':main()
