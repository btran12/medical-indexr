import json
import os

import boto3
from boto3.dynamodb.conditions import Key

from tokenizer import tokenize_description

dynamodb = boto3.resource('dynamodb')


def response(status_code, body):
    return {
        'statusCode': status_code,
        'headers': {
            'content-type': 'application/json',
            'access-control-allow-origin': '*',
        },
        'body': json.dumps(body),
    }


def parse_body(event):
    body = (event or {}).get('body')
    if not body:
        return {}
    if isinstance(body, dict):
        return body
    return json.loads(body)


def get_param(event, body, name, fallback=None):
    params = (event or {}).get('queryStringParameters') or {}
    return params.get(name) or body.get(name) or fallback


def parse_systems(value):
    if isinstance(value, list):
        return [item for item in value if item]
    if isinstance(value, str) and value.strip():
        return [item.strip() for item in value.split(',') if item.strip()]
    return ['i10cm', 'i10pcs']


def list_indexed_versions(table):
    result = table.query(KeyConditionExpression=Key('pk').eq('VERSION'))
    versions = [item['sk'] for item in result.get('Items', []) if item.get('sk')]
    while 'LastEvaluatedKey' in result:
        result = table.query(
            KeyConditionExpression=Key('pk').eq('VERSION'),
            ExclusiveStartKey=result['LastEvaluatedKey'],
        )
        versions.extend(item['sk'] for item in result.get('Items', []) if item.get('sk'))
    return sorted(set(versions))


def resolve_versions(table, requested_version):
    requested = str(requested_version or os.environ.get('ICD_VERSION', '2026')).lower()
    if requested == 'all':
        versions = list_indexed_versions(table)
        return versions or [os.environ.get('ICD_VERSION', '2026')]
    if requested == 'latest':
        versions = list_indexed_versions(table)
        return [versions[-1]] if versions else [os.environ.get('ICD_VERSION', '2026')]
    return [requested_version or os.environ.get('ICD_VERSION', '2026')]


def query_token(table, version, token, systems, limit_per_token):
    items = []
    kwargs = {
        'KeyConditionExpression': Key('pk').eq(f'TOKEN#{version}#{token}'),
        'Limit': limit_per_token,
    }

    while True:
        result = table.query(**kwargs)
        for item in result.get('Items', []):
            if item.get('system') in systems:
                items.append(item)
        if 'LastEvaluatedKey' not in result or len(items) >= limit_per_token:
            break
        kwargs['ExclusiveStartKey'] = result['LastEvaluatedKey']

    return items[:limit_per_token]


def score_result(item, tokens, matched_tokens):
    score = len(matched_tokens)
    if not item.get('isHeader'):
        score += 1
    code = item.get('code', '').lower()
    if any(code == token for token in tokens):
        score += 10
    elif any(code.startswith(token) for token in tokens):
        score += 3
    return score


def code_key(version, system, code):
    return {
        'pk': f'CODE#{version}#{system}#{code}',
        'sk': 'META',
    }


def batch_get_code_items(table, candidates):
    if not candidates:
        return {}

    client = table.meta.client
    table_name = table.name
    keys = [
        code_key(value['item']['version'], value['item']['system'], value['item']['code'])
        for value in candidates
    ]
    code_items = {}

    for index in range(0, len(keys), 100):
        request = {
            table_name: {
                'Keys': keys[index:index + 100],
            }
        }
        while request.get(table_name, {}).get('Keys'):
            response_data = client.batch_get_item(RequestItems=request)
            for item in response_data.get('Responses', {}).get(table_name, []):
                key = f"{item['version']}#{item['system']}#{item['code']}"
                code_items[key] = item
            request = response_data.get('UnprocessedKeys', {})

    return code_items


def handler(event, context):
    body = parse_body(event)
    query = get_param(event, body, 'q') or get_param(event, body, 'query')
    if not query:
        return response(400, {'message': 'Query is required. Use ?q=word or JSON body {"query":"word"}.'})

    requested_version = get_param(event, body, 'version', os.environ.get('ICD_VERSION', '2026'))
    mode = str(get_param(event, body, 'mode', 'all')).lower()
    limit = min(int(get_param(event, body, 'limit', os.environ.get('QUERY_LIMIT', '50'))), 200)
    systems = parse_systems(get_param(event, body, 'systems'))
    tokens = tokenize_description(query)

    if not tokens:
        return response(200, {'query': query, 'tokens': tokens, 'mode': mode, 'count': 0, 'results': []})

    table = dynamodb.Table(os.environ['TABLE_NAME'])
    versions = resolve_versions(table, requested_version)
    limit_per_token = max(limit * 4, 50)
    by_code = {}

    for version in versions:
        for token in tokens:
            for item in query_token(table, version, token, systems, limit_per_token):
                key = f"{item['version']}#{item['system']}#{item['code']}"
                current = by_code.setdefault(key, {'item': item, 'matchedTokens': set()})
                current['matchedTokens'].add(token)

    candidate_values = list(by_code.values())
    code_items = batch_get_code_items(table, candidate_values)

    results = []
    for value in candidate_values:
        matched_tokens = sorted(value['matchedTokens'])
        if mode != 'any' and len(matched_tokens) != len(tokens):
            continue
        token_item = value['item']
        key = f"{token_item['version']}#{token_item['system']}#{token_item['code']}"
        item = code_items.get(key, token_item)
        results.append({
            'version': item['version'],
            'system': item['system'],
            'code': item['code'],
            'isHeader': item.get('isHeader', False),
            'shortDescription': item.get('shortDescription', ''),
            'longDescription': item.get('longDescription', ''),
            'matchedTokens': matched_tokens,
            'score': score_result(item, tokens, matched_tokens),
        })

    results.sort(key=lambda item: (-item['score'], item['system'], item['code']))
    results = results[:limit]

    return response(200, {
        'query': query,
        'requestedVersion': requested_version,
        'searchedVersions': versions,
        'tokens': tokens,
        'mode': mode,
        'count': len(results),
        'results': results,
    })
