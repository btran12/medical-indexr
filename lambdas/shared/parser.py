from datetime import datetime, timezone

from tokenizer import tokenize_description

ORDER_COLUMNS = {
    'order_number': (0, 5),
    'code': (6, 14),
    'header_flag': (14, 15),
    'short_description': (16, 76),
    'long_description': (77, None),
}


def clean_text(value):
    return ' '.join((value or '').strip().split())


def parse_order_line(line, system, version):
    if not line or not line.strip():
        return None

    order_start, order_end = ORDER_COLUMNS['order_number']
    code_start, code_end = ORDER_COLUMNS['code']
    flag_start, flag_end = ORDER_COLUMNS['header_flag']
    short_start, short_end = ORDER_COLUMNS['short_description']
    long_start, _ = ORDER_COLUMNS['long_description']

    order_number_text = line[order_start:order_end].strip()
    code = line[code_start:code_end].strip()
    header_flag = line[flag_start:flag_end].strip()
    short_description = clean_text(line[short_start:short_end])
    long_description = clean_text(line[long_start:])

    if not order_number_text or not code or not long_description:
        raise ValueError(f'Unable to parse {system} order line: {line}')

    return {
        'version': version,
        'system': system,
        'code': code,
        'orderNumber': int(order_number_text),
        'isHeader': header_flag == '0',
        'shortDescription': short_description,
        'longDescription': long_description,
        'tokens': tokenize_description(long_description),
        'indexedText': long_description.lower(),
        'source': 'cms-icd10-order-file',
        'updatedAt': datetime.now(timezone.utc).isoformat(),
    }


def parse_order_file(content, system, version):
    records = []
    for line in content.splitlines():
        parsed = parse_order_line(line, system=system, version=version)
        if parsed:
            records.append(parsed)
    return records
