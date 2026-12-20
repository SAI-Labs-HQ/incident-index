# logfilter

Entfernt personenbezogene Daten aus den Zugriffslogs der Praxis-Terminbuchung, bevor sie an den Log-Dienst gehen.
Maskiert werden E-Mail-Adressen, Telefonnummern und Versichertennummern.

    python3 -m filter < zugriff.log

Der Dauerlauf für den Filter liegt in `lauf/`.
