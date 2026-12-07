"""Arabic-Indic digits normalisation.

Egyptian shoppers type phone numbers and prices with ٠١٢٣٤٥٦٧٨٩ (and sometimes
the Persian ۰۱۲۳۴۵۶۷۸۹). Stored as typed, those break phone checks, price
parsing and search, so anything numeric is normalised on the way in.
"""

_ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_digits(value):
    """Return the same text with Arabic-Indic digits turned into ASCII digits."""
    if value is None:
        return None
    return str(value).translate(_ARABIC_INDIC)
