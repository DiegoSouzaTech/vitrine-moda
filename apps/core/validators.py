import re
from django.core.exceptions import ValidationError

HEX_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')


def validate_hex_color(value):
    if not HEX_COLOR_RE.fullmatch((value or '').strip()):
        raise ValidationError('Informe uma cor HEX válida (ex: #111111).', code='invalid_hex')


def normalize_br_phone(value):
    """Devolve DDD + número (10 ou 11 dígitos) ou levanta ValidationError."""
    digits = re.sub(r'\D', '', value or '')
    if len(digits) in (12, 13) and digits.startswith('55'):
        digits = digits[2:]
    if len(digits) not in (10, 11):
        raise ValidationError('Informe DDD e número. Ex: (81) 99999-9999.', code='invalid_phone')
    ddd, number = digits[:2], digits[2:]
    if '0' in ddd:
        raise ValidationError('DDD inválido.', code='invalid_ddd')
    if len(number) == 9 and number[0] != '9':
        raise ValidationError('Celular deve começar com 9 depois do DDD.', code='invalid_mobile')
    if len(number) == 8 and number[0] not in '2345':
        raise ValidationError('Telefone fixo inválido.', code='invalid_landline')
    if len(set(number)) == 1:
        raise ValidationError('Número inválido.', code='invalid_phone')
    return digits


def validate_br_phone(value):
    normalize_br_phone(value)


def format_br_phone(value):
    digits = normalize_br_phone(value)
    ddd, number = digits[:2], digits[2:]
    cut = len(number) - 4
    return f'({ddd}) {number[:cut]}-{number[cut:]}'


def whatsapp_digits(value):
    return '55' + normalize_br_phone(value)