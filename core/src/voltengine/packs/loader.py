from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import yaml

from .models import PackManifest, ResolvedPack

DEFAULT_STANDARDS = Path(__file__).resolve().parents[4] / 'standards'


def _normal_bytes(path: Path) -> bytes:
    return path.read_bytes().replace(b'\r\n', b'\n').replace(b'\r', b'\n')


def compute_pack_sha256(path: str | Path) -> str:
    root = Path(path)
    digest = hashlib.sha256()
    for file in sorted((p for p in root.rglob('*') if p.is_file()), key=lambda p: p.relative_to(root).as_posix()):
        rel = file.relative_to(root).as_posix().encode('utf-8')
        digest.update(rel + b'\0' + _normal_bytes(file) + b'\0')
    return digest.hexdigest()


def _deep_merge(parent: dict[str, Any], child: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(parent)
    for key, value in child.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = deepcopy(value)
    return out


def _root(root: str | Path | None) -> Path:
    if root is not None:
        p = Path(root)
        return p if p.name == 'packs' else p / 'packs'
    env = os.getenv('VOLTENGINE_STANDARDS')
    if env:
        p = Path(env)
        return p if p.name == 'packs' else p / 'packs'
    return DEFAULT_STANDARDS / 'packs'


def _load(path: Path, packs_root: Path, stack: tuple[str, ...]) -> dict[str, Any]:
    manifest_path = path / 'pack.volt.json'
    if not manifest_path.is_file():
        raise FileNotFoundError(f'No pack.volt.json in {path}')
    manifest = PackManifest.model_validate_json(manifest_path.read_text(encoding='utf-8-sig'))
    if manifest.id in stack:
        raise ValueError('Standards pack inheritance cycle: ' + ' -> '.join((*stack, manifest.id)))
    entries = manifest.entry_points
    own_rules = yaml.safe_load((path / entries['rules']).read_text(encoding='utf-8-sig')) if entries.get('rules') else {}
    own_catalog: dict[str, dict[str, Any]] = {}
    for rel in entries.get('catalog', []):
        data = json.loads((path / rel).read_text(encoding='utf-8-sig'))
        records = data if isinstance(data, list) else data.get('items', [])
        for rec in records:
            if isinstance(rec, dict) and 'id' in rec:
                own_catalog[rec['id']] = rec
    own_rates = {}
    for currency, rel in entries.get('rates', {}).items():
        card = json.loads((path / rel).read_text(encoding='utf-8-sig'))
        own_rates[currency] = card.get('items', {})
    own_templates = {key: (path / rel).resolve() for key, rel in entries.get('templates', {}).items()}
    own_locales = {key: json.loads((path / rel).read_text(encoding='utf-8-sig')) for key, rel in entries.get('locales', {}).items()}
    result = {'manifest':manifest.model_dump(), 'base':path, 'grid':deepcopy(manifest.grid_defaults), 'rules':own_rules or {}, 'catalog':own_catalog, 'rates':own_rates, 'templates':own_templates, 'locales':own_locales}
    if manifest.extends:
        parent_id = manifest.extends.split('@', 1)[0]
        parent_path = packs_root / parent_id
        parent = _load(parent_path, packs_root, (*stack, manifest.id))
        result['grid'] = _deep_merge(parent['grid'], result['grid'])
        result['rules'] = _deep_merge(parent['rules'], result['rules'])
        result['catalog'] = {**parent['catalog'], **result['catalog']}
        result['rates'] = {**parent['rates'], **result['rates']}
        result['templates'] = {**parent['templates'], **result['templates']}
        result['locales'] = {**parent['locales'], **result['locales']}
    return result


def load_pack(pack_id: str, root: str | Path | None = None) -> ResolvedPack:
    packs_root = _root(root)
    path = packs_root / pack_id
    if not path.is_dir():
        raise FileNotFoundError(f'Unknown standards pack: {pack_id}')
    data = _load(path, packs_root, ())
    manifest = data['manifest']
    return ResolvedPack(id=manifest['id'], version=manifest['version'], sha256=compute_pack_sha256(path), grid_defaults=data['grid'], rules=data['rules'], catalog=data['catalog'], rates=data['rates'], templates=data['templates'], locales=data['locales'])


def list_packs(root: str | Path | None = None) -> list[dict[str, str]]:
    packs_root = _root(root)
    results=[]
    for folder in sorted(packs_root.iterdir()) if packs_root.exists() else []:
        file=folder/'pack.volt.json'
        if file.is_file():
            m=PackManifest.model_validate_json(file.read_text(encoding='utf-8-sig'))
            results.append({'id':m.id,'version':m.version})
    return results


def lookup_rate(pack: ResolvedPack, item_id: str, currency: str) -> dict[str, Any] | None:
    return pack.rates.get(currency, {}).get(item_id)

