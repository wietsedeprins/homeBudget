from app.core.masking import mask_iban, mask_ibans_in_text

# Fictief voorbeeld-IBAN (geen echte rekening).
FAKE_IBAN = "BE68539007547034"


def test_mask_iban_compact() -> None:
    assert mask_iban(FAKE_IBAN) == "BE** **** **** 7034"


def test_mask_iban_with_spaces_and_lowercase() -> None:
    assert mask_iban("be68 5390 0754 7034") == "BE** **** **** 7034"


def test_mask_iban_too_short() -> None:
    assert mask_iban("BE12") == "****"
    assert mask_iban("") == "****"


def test_mask_ibans_in_text() -> None:
    masked = mask_ibans_in_text(f"Overschrijving van BE68 5390 0754 7034 naar {FAKE_IBAN}")
    assert "5390" not in masked
    assert masked.count("BE** **** **** 7034") == 2
