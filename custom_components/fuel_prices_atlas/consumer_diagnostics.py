"""Input-free flow lifecycle metadata. No exception messages or personal values."""
from functools import wraps
import logging
import re
from uuid import uuid4

LOGGER=logging.getLogger(__name__)


def observe(stage):
    def decorate(function):
        @wraps(function)
        async def wrapped(flow,*args,**kwargs):
            trace=getattr(flow,'_consumer_trace',None)
            if trace is None:trace=flow._consumer_trace=uuid4().hex[:12]
            LOGGER.debug('FPA flow stage=%s outcome=entered trace=%s',stage,trace)
            try:result=await function(flow,*args,**kwargs)
            except Exception as error:
                cls=type(error).__name__
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',cls):cls='UnexpectedException'
                LOGGER.error('FPA flow stage=%s outcome=backend_exception exception=%s trace=%s',stage,cls,trace)
                raise
            outcome='validation_failed' if result.get('errors') else str(result.get('type','unknown'))
            if outcome not in ('validation_failed','form','menu','create_entry','abort'):outcome='other'
            LOGGER.debug('FPA flow stage=%s outcome=%s trace=%s',stage,outcome,trace)
            return result
        return wrapped
    return decorate
