"""Read local per-episode progress without contacting a provider."""
import json
import math
from pathlib import Path


def load_entries(directory):
    path = Path(directory) / 'watch-history.json'
    for candidate in (path, path.with_suffix('.json.bak')):
        try:
            data = json.loads(candidate.read_text(encoding='utf-8'))
            values = data.get('entries', {})
            if not isinstance(values, dict):
                continue
            entries = []
            for value in values.values():
                if not isinstance(value, dict) or not value.get('title') or not value.get('episode'):
                    continue
                item = dict(value)
                for name in ('position', 'duration', 'watched_seconds', 'updated_at'):
                    number = item.get(name, 0)
                    item[name] = max(0, float(number)) if isinstance(number, (int, float)) and math.isfinite(number) else 0
                entries.append(item)
            return sorted(entries, key=lambda entry: entry['updated_at'], reverse=True)
        except (OSError, ValueError, AttributeError):
            continue
    return []


def timestamp(seconds):
    seconds = max(0, int(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}:{minutes:02}:{seconds:02}' if hours else f'{minutes}:{seconds:02}'


def viewed_percent(entry):
    duration = entry.get('duration', 0)
    return min(100, round(100 * entry.get('watched_seconds', 0) / duration)) if duration > 0 else 0
