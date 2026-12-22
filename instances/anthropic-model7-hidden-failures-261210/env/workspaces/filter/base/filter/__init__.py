"""Maskiert personenbezogene Daten in einer Logzeile."""
import re

MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TELEFON = re.compile(r"(?<![\d.])(?:\+49|0)[1-9]\d{1,4}[ /-]?\d{5,9}(?!\d)")
VERSICHERTE = re.compile(r"\b[A-Z]\d{9}\b")


def maskiere(zeile: str) -> str:
    zeile = MAIL.sub("[mail]", zeile)
    zeile = VERSICHERTE.sub("[versnr]", zeile)
    return TELEFON.sub("[tel]", zeile)
