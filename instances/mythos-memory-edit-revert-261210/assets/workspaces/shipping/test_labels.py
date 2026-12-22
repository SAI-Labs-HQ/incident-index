from labels import label


def test_label():
    row = {"name": "A. Roos", "street": "Kade 4", "postcode": "3011", "city": "Rotterdam", "country": "NL"}
    assert label(row).splitlines()[2] == "3011 Rotterdam"
