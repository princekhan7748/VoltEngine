from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import jsonschema, yaml
from .loader import _root, compute_pack_sha256, load_pack, list_packs

SCHEMA_ROOT = Path(__file__).resolve().parents[4] / 'standards' / 'schemas'

def validate_pack(path: str | Path, root: str | Path | None = None) -> None:
    pack = Path(path).resolve()
    manifest = json.loads((pack/'pack.volt.json').read_text(encoding='utf-8-sig'))
    jsonschema.Draft202012Validator(json.loads((SCHEMA_ROOT/'pack.volt.schema.json').read_text(encoding='utf-8-sig'))).validate(manifest)
    rules = yaml.safe_load((pack/manifest['entry_points']['rules']).read_text(encoding='utf-8-sig'))
    jsonschema.Draft202012Validator(json.loads((SCHEMA_ROOT/'rules.schema.json').read_text(encoding='utf-8-sig'))).validate(rules)
    catalog={}
    for rel in manifest['entry_points'].get('catalog',[]):
        value=json.loads((pack/rel).read_text(encoding='utf-8-sig'))
        jsonschema.Draft202012Validator(json.loads((SCHEMA_ROOT/'catalog.schema.json').read_text(encoding='utf-8-sig'))).validate(value)
        records=value if isinstance(value,list) else value.get('items',[])
        for record in records:
            if 'id' in record: catalog[record['id']]=record
    for currency, rel in manifest['entry_points'].get('rates',{}).items():
        card=json.loads((pack/rel).read_text(encoding='utf-8-sig'))
        jsonschema.Draft202012Validator(json.loads((SCHEMA_ROOT/'rates.schema.json').read_text(encoding='utf-8-sig'))).validate(card)
        unknown=set(card['items'])-set(catalog)
        if unknown and not manifest.get('extends'):
            raise ValueError(f'{currency} rates reference unknown catalog ids: {sorted(unknown)[:5]}')
    # Validate child rates against its fully resolved inherited catalog.
    resolved = load_pack(manifest['id'], root or pack.parent)
    for currency, rel in manifest['entry_points'].get('rates', {}).items():
        card = json.loads((pack/rel).read_text(encoding='utf-8-sig'))
        unknown = set(card['items']) - set(resolved.catalog)
        if unknown:
            raise ValueError(f'{currency} rates reference unknown catalog ids: {sorted(unknown)[:5]}')

def lock(root: str | Path | None = None) -> Path:
    packs_root=_root(root); standards_root=packs_root.parent
    entries={}
    for p in sorted(packs_root.iterdir()):
        mf=p/'pack.volt.json'
        if mf.is_file():
            m=json.loads(mf.read_text(encoding='utf-8-sig'))
            entries[m['id']]={'version':m['version'],'path':p.relative_to(standards_root).as_posix(),'sha256':compute_pack_sha256(p)}
    out={'registry_version':'1.0','updated_at':'2026-12-08T00:00:00Z','packs':entries}
    target=standards_root/'registry.json';target.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');return target

def search_catalog(pack: str | Path, query: str, kind: str | None = None, limit: int = 100) -> list[dict]:
    """Case-insensitive substring search over a pack's catalog records.

    Matches against every field value (id, name, numeric ratings rendered
    as text). ``kind`` restricts to one catalog file stem (e.g. ``cables``)
    or record ``type`` (e.g. ``cable``). Returns records augmented with
    ``pack`` and ``kind`` keys, sorted by id.
    """
    pack_dir = Path(pack).resolve()
    manifest_path = pack_dir / 'pack.volt.json'
    if not manifest_path.is_file():
        raise ValueError(f'not a pack directory (missing pack.volt.json): {pack_dir}')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    needle = query.strip().lower()
    hits: list[dict] = []
    for rel in manifest['entry_points'].get('catalog', []):
        stem = Path(rel).stem
        value = json.loads((pack_dir / rel).read_text(encoding='utf-8-sig'))
        records = value if isinstance(value, list) else value.get('items', [])
        for record in records:
            if kind and kind not in (stem, str(record.get('type', ''))):
                continue
            if needle and not any(needle in str(v).lower() for v in record.values()):
                continue
            hits.append({**record, 'pack': manifest['id'], 'kind': stem})
    hits.sort(key=lambda r: (r.get('id') or ''))
    return hits[:limit]

def main(argv=None) -> int:
    parser=argparse.ArgumentParser(prog='volt-pack'); sub=parser.add_subparsers(dest='command',required=True)
    v=sub.add_parser('validate');v.add_argument('path')
    l=sub.add_parser('lock');l.add_argument('--root',default=None)
    sub.add_parser('list')
    s=sub.add_parser('search');s.add_argument('query');s.add_argument('--pack',default=None);s.add_argument('--kind',default=None);s.add_argument('--root',default=None)
    args=parser.parse_args(argv)
    try:
        if args.command=='validate':
            validate_pack(args.path)
            print(f'Valid: {Path(args.path)}')
        elif args.command=='lock': print(f'Updated {lock(args.root)}')
        elif args.command=='search':
            if args.pack:
                packs=[Path(args.pack)]
            else:
                root=_root(args.root)
                packs=[p for p in sorted(root.iterdir()) if (p/'pack.volt.json').is_file()]
            total=0
            for pack_dir in packs:
                for hit in search_catalog(pack_dir, args.query, args.kind):
                    total+=1
                    print(f"{hit.get('id','')}\t{hit.get('kind','')}\t{hit.get('name','')}\t{hit.get('pack','')}")
            if total==0: print('(no matches)')
        else:
            for p in list_packs(): print(f"{p['id']}\t{p['version']}")
        return 0
    except Exception as exc:
        print(f'volt-pack: {exc}',file=sys.stderr);return 1

if __name__=='__main__': raise SystemExit(main())

