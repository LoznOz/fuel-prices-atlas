"""HA display context; browser Intl formats dates without a new dependency."""
from .frontend_datetime import script

SCRIPT=script('development_presentation.js')

def presentation(data,*,time_zone,language,country=None):
    """Return settings only, leaving raw rows and diagnostics untouched.

    This unauthenticated loopback endpoint has instance settings only. A HA
    frontend consumer resolves its own effective preferences in JavaScript;
    never fetch another user's preferences or use provider jurisdiction.
    """
    locale=language.replace('_','-') if type(language) is str and language else 'en'
    if '-' not in locale and type(country) is str and len(country)==2 and country.isalpha():
        locale+='-'+country.upper()
    return {'time_zone':time_zone,'locale':locale}
