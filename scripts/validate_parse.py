import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lambdas' / 'shared'))

from parser import parse_order_file

version = '2026'
data_dir = ROOT / 'data' / version
files = [
    ('i10cm', data_dir / f'icd10cm_order_{version}.txt'),
    ('i10pcs', data_dir / f'icd10pcs_order_{version}.txt'),
]

for system, path in files:
    content = path.read_text(encoding='utf-8')
    records = parse_order_file(content, system=system, version=version)
    sample = next((record for record in records if not record['isHeader']), records[0])
    print({
        'system': system,
        'count': len(records),
        'firstCode': records[0]['code'],
        'firstLongDescription': records[0]['longDescription'],
        'sampleCode': sample['code'],
        'sampleTokens': sample['tokens'][:12],
    })
