import os
import re
from urllib.parse import unquote_plus
from decimal import Decimal

import boto3

from parser import parse_order_file

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')

FILES = [
    ('i10cm', 'ICD10CM_KEY', 'icd10cm_order_{version}.txt'),
    ('i10pcs', 'ICD10PCS_KEY', 'icd10pcs_order_{version}.txt'),
]
VERSION_KEY_RE = re.compile(r'(?P<version>\d{4})/icd10(?:cm|pcs)_order_(?P=version)\.txt$')


def code_pk(record):
    return f"CODE#{record['version']}#{record['system']}#{record['code']}"


def token_pk(version, token):
    return f'TOKEN#{version}#{token}'


def token_sk(record):
    header_rank = '1' if record['isHeader'] else '0'
    return f"{record['system']}#{header_rank}#{record['code']}"


def decimal_safe(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, list):
        return [decimal_safe(item) for item in value]
    if isinstance(value, dict):
        return {key: decimal_safe(item) for key, item in value.items()}
    return value


def read_s3_text(bucket, key):
    response = s3.get_object(Bucket=bucket, Key=key)
    return response['Body'].read().decode('utf-8')


def versions_from_event(event):
    versions = set()
    for record in (event or {}).get('Records', []):
        key = unquote_plus(record.get('s3', {}).get('object', {}).get('key', ''))
        match = VERSION_KEY_RE.search(key)
        if match:
            versions.add(match.group('version'))
    return sorted(versions)


def key_for_file(env_key_name, key_pattern, version):
    configured_key = os.environ.get(env_key_name)
    if configured_key:
        return configured_key.format(version=version)
    return f'{version}/{key_pattern.format(version=version)}'


def put_code_and_token_items(batch, record):
    base = decimal_safe(record)
    batch.put_item(
        Item={
            'pk': code_pk(record),
            'sk': 'META',
            'entityType': 'CODE',
            **base,
        }
    )

    for token in record['tokens']:
        batch.put_item(
            Item={
                'pk': token_pk(record['version'], token),
                'sk': token_sk(record),
                'entityType': 'TOKEN_CODE',
                'version': record['version'],
                'system': record['system'],
                'code': record['code'],
                'isHeader': record['isHeader'],
                'matchedToken': token,
                'updatedAt': record['updatedAt'],
            }
        )


def put_version_item(batch, version):
    batch.put_item(
        Item={
            'pk': 'VERSION',
            'sk': version,
            'entityType': 'VERSION',
            'version': version,
        }
    )


def handler(event, context):
    table_name = os.environ['TABLE_NAME']
    bucket = os.environ['DATA_BUCKET']
    versions = versions_from_event(event)
    if (event or {}).get('Records') and not versions:
        return {'ignored': True, 'reason': 'No ICD order-file version found in S3 event keys.'}
    if not versions:
        versions = [str((event or {}).get('version') or os.environ.get('ICD_VERSION', '2026'))]
    table = dynamodb.Table(table_name)

    summary = {
        'versions': versions,
        'table': table_name,
        'bucket': bucket,
        'systems': {},
        'totalCodes': 0,
        'totalTokenItems': 0,
    }

    with table.batch_writer(overwrite_by_pkeys=['pk', 'sk']) as batch:
        for version in versions:
            put_version_item(batch, version)
            summary['systems'][version] = {}
            for system, env_key_name, key_pattern in FILES:
                key = key_for_file(env_key_name, key_pattern, version)
                content = read_s3_text(bucket, key)
                records = parse_order_file(content, system=system, version=version)

                token_items = 0
                for record in records:
                    put_code_and_token_items(batch, record)
                    token_items += len(record['tokens'])

                summary['systems'][version][system] = {
                    's3Key': key,
                    'codes': len(records),
                    'tokenItems': token_items,
                }
                summary['totalCodes'] += len(records)
                summary['totalTokenItems'] += token_items

    return summary
