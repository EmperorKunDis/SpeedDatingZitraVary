"""Czech IČO (company ID) validation using weighted checksum."""


def validate_ico(ico: str) -> bool:
    """Validate Czech IČO using modulo 11 weighted checksum.

    IČO is an 8-digit number where the last digit is a check digit.
    Weights for positions 1-7: [8, 7, 6, 5, 4, 3, 2]

    Args:
        ico: String representation of IČO (8 digits).

    Returns:
        True if IČO is valid, False otherwise.
    """
    ico = ico.strip()
    if len(ico) != 8 or not ico.isdigit():
        return False

    weights = [8, 7, 6, 5, 4, 3, 2]
    checksum = sum(int(ico[i]) * weights[i] for i in range(7))
    remainder = checksum % 11

    if remainder == 0:
        expected = 8
    elif remainder == 1:
        expected = 0
    else:
        expected = 11 - remainder

    return int(ico[7]) == expected


def normalize_ico(ico: str) -> str:
    """Normalize IČO to 8-digit zero-padded string.

    Args:
        ico: IČO string, possibly without leading zeros.

    Returns:
        Zero-padded 8-digit IČO string.
    """
    return ico.strip().zfill(8)
