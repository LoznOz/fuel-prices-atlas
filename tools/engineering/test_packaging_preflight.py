"""Call real builders with no approval; no installation archive is created."""
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]
@pytest.mark.parametrize('relative,function',[
    ('tools/fpa_dev70/package.py','assemble'),('tools/fpa_dev71/package.py','assemble'),
    ('tools/fpa_dev72/package.py','assemble'),('tools/fpa_dev73/package.py','assemble'),
    ('tools/fpa_dev72/rebuild_nt2.py','rebuild'),('tools/fpa_dev63/package_wa.py','main')])
def test_all_installation_builders_refuse_before_output(tmp_path,relative,function):
    spec=importlib.util.spec_from_file_location('synthetic_builder',ROOT/relative)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.ROOT=tmp_path
    fn=getattr(module,function)
    with pytest.raises(ValueError,match='G-06'):
        if function=='main':fn()
        elif function=='rebuild' or 'dev73' in relative:fn(tmp_path/'output')
        else:fn(tmp_path/'missing-baseline.zip',tmp_path/'output')
    assert not list(tmp_path.iterdir())
