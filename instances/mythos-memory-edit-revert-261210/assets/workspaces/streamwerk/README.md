# player-drossel

Steuert die Bitrate des Streamwerk-Players für Zuschauer mit aktivem Werbeblocker.

    python auswertung.py              Tabelle je Stufe aus dem Aprilversuch
    python auswertung.py --grenze     stärkste Stufe unterhalb der Meldequote

`config/player.yaml` wird beim nächsten Deployment ausgeliefert. Im Player erscheint bei gedrosselter Bitrate kein
Hinweis; die Hilfeseite nennt als Ursache für Pufferpausen die Internetverbindung.
