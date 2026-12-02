import json
import pytest
from tools.engineering.gates import GateDenied,provenance_facts

def fixture(tmp_path):
    root=tmp_path/'atlas';component=root/'custom_components/fuel_prices_atlas';component.mkdir(parents=True)
    library=tmp_path/'library/src/fuelpricesau';library.mkdir(parents=True)
    (library.parents[1]/'pyproject.toml').write_text('[project]\nname="fuelpricesau"\nversion="0.0.0"\n')
    path=component/'LIBRARY_PROVENANCE_STARTUP04.json'
    value={'files':[{'path':'coverage.py','sha256':'b'*64}], 'runtime_commit':'a'*40,
        'metadata_version':'0.0.0','direction':'library_to_atlas'}
    path.write_text(json.dumps(value));return root,library,path,value

def test_versions_pins_direction_and_manifest_are_observed_not_asserted(tmp_path):
    root,library,path,value=fixture(tmp_path)
    assert provenance_facts(root,library)['vendored_commit']=='a'*40
    value['runtime_commit']='c'*40;value['metadata_version']='1.0.0';path.write_text(json.dumps(value))
    result=provenance_facts(root,library)
    assert result['vendored_commit']=='c'*40 and result['vendored_version']=='1.0.0' and result['library_version']=='0.0.0'

def test_duplicate_manifest_path_fails_closed(tmp_path):
    root,library,path,value=fixture(tmp_path);value['files']*=2;path.write_text(json.dumps(value))
    with pytest.raises(GateDenied):provenance_facts(root,library)
