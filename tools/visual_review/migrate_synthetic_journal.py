"""Migrate only an owned, stopped native-review fixture for restart testing."""
import json
from pathlib import Path
import sys

from native_review import descriptor


def main(path):
    value = descriptor(path)
    config = Path(value['config'])
    journal = config / '.storage' / 'fuel_prices_au_routine_v1' / 'QLD'
    if not journal.is_dir() or journal.is_symlink():
        raise ValueError('Synthetic Queensland journal is unavailable')
    origin = json.loads((journal / 'origin.json').read_text(encoding='utf-8'))
    if origin.get('provider') != 'QLD':
        raise ValueError('Unexpected synthetic journal provider')
    sys.path.insert(0, str(config))
    sys.path.insert(0, str(config / 'custom_components' / 'fuel_prices_atlas' / '_vendor'))
    from custom_components.fuel_prices_atlas.routine_journal import ACTIVE
    from custom_components.fuel_prices_atlas.routine_sequence import sequence_tip
    from custom_components.fuel_prices_atlas.routine_storage import Store

    store = Store(journal, 'QLD', origin['account'], origin['connection'], origin['ceiling'])
    try:
        before = sequence_tip(store.state())
        charges = store.charges()
        store.activate_checkpoint()
        if (not (store._journal_path() / ACTIVE).is_file()
                or sequence_tip(store.state()) != before or store.charges() != charges):
            raise ValueError('Synthetic checkpoint changed accounting')
    finally:
        store.close()
    print('Synthetic checkpoint verified')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Expected one synthetic native-review descriptor')
    main(sys.argv[1])
