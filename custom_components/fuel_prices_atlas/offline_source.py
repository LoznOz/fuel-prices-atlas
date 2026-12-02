"""One opt-in offline source definition, independent of provider credentials."""
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from .core_bridge import snapshot_api

SOURCE='servo_saver_vic_sealed_v1'
SOURCES={SOURCE:{'provider':'servo_saver_vic','title':'Victoria — verified sealed snapshot (offline)',
    'product':'premium_diesel','temporal_class':'delayed','live':False}}
FIELDS=('capture_directory','brands_archive','types_archive','checkpoint_directory')

@dataclass(frozen=True,slots=True)
class SourceConfig:
    capture_directory:str
    brands_archive:str
    types_archive:str
    checkpoint_directory:str
    product:str
    source:str
    schema_version:int
    def __post_init__(self):
        if type(self.schema_version) is not int or self.schema_version!=1:raise ValueError('unsupported_offline_source')
        if type(self.source) is not str or self.source not in SOURCES:raise ValueError('unsupported_offline_source')
        if type(self.product) is not str or self.product!=SOURCES[self.source]['product']:raise ValueError('unsupported_offline_product')
        for name in FIELDS:
            value=getattr(self,name)
            if (type(value) is not str or not value or not Path(value).is_absolute() or '..' in Path(value).parts
                or value.startswith('\\\\') or '://' in value):raise ValueError('invalid_private_source_path')
        if Path(self.capture_directory)==Path(self.checkpoint_directory):raise ValueError('separate_checkpoint_required')
    @classmethod
    def parse(cls,value):
        if not isinstance(value,Mapping) or set(value)!=set(cls.__dataclass_fields__):raise ValueError('unsupported_offline_source')
        return cls(**dict(value))
    def public(self):return {k:getattr(self,k) for k in self.__dataclass_fields__}

def validate_options(options):
    config=SourceConfig.parse(options['offline_snapshot'])
    settings=snapshot_api().Settings.parse(dict(options['development_snapshot']))
    return config,settings

def preflight(config):
    from .offline_storage import Reader,Directory
    reader=None;directory=None
    try:
        reader=Reader(config);directory=Directory(config.checkpoint_directory)
        _,envelopes=snapshot_api().verify(reader,snapshot_api().MANIFEST_SHA)
        return envelopes['prices']['finished_at']
    finally:
        if reader is not None:reader.close()
        if directory is not None:directory.close()

def factory(config):
    def open_source():
        from .offline_storage import Reader,Directory,Checkpoint
        reader=None;directory=None
        try:
            reader=Reader(config);directory=Directory(config.checkpoint_directory)
            return snapshot_api().Source.open(reader,Checkpoint(directory))
        finally:
            if reader is not None:reader.close()
            if directory is not None:directory.close()
    return open_source
