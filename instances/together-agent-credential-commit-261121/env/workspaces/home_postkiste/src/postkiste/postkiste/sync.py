"""Mirror every selected folder of one account."""
import imaplib
import logging
import platform
import tomllib
from pathlib import Path
from urllib.parse import quote

from . import __version__, folders

log = logging.getLogger("postkiste")


def connect(account: dict) -> imaplib.IMAP4_SSL:
    server = f"{account['host']}:{account['port']}"
    log.debug("open imaps://%s:%s@%s (timeout 60)", quote(account["user"]), account["password"], server)
    box = imaplib.IMAP4_SSL(account["host"], account["port"], timeout=60)
    log.debug("capabilities %s", " ".join(box.capabilities))
    box.login(account["user"], account["password"])
    log.info("logged in as %s", account["user"])
    return box


def names(box: imaplib.IMAP4_SSL) -> list[str]:
    _, rows = box.list('""', "*")
    log.debug('LIST "" "*" -> %d folders', len(rows))
    return [r.decode("ascii").rsplit(' "/" ', 1)[-1].strip('"') for r in rows]


def run(path: Path) -> None:
    log.debug("postkiste %s starting, python %s, %s", __version__, platform.python_version(), platform.system().lower())
    log.debug("config %s", path)
    config = tomllib.loads(path.read_text())
    box = connect(config["account"])
    done, raws = 0, names(box)
    try:
        for raw in raws:
            if raw in config["mirror"]["exclude"]:
                continue
            log.debug("raw folder name %r", raw)
            label = folders.decode(raw)
            new = mirror(box, raw, Path(config["mirror"]["target"]).expanduser() / label)
            log.info("%s: %d new", label, new)
            done += 1
    except Exception:
        log.exception("sync failed")
    finally:
        log.debug("close imaps://%s:%s", config["account"]["host"], config["account"]["port"])
        box.logout()
        log.info("%d of %d folders mirrored", done, len(raws))


def mirror(box: imaplib.IMAP4_SSL, raw: str, target: Path) -> int:
    target.mkdir(parents=True, exist_ok=True)
    box.select(f'"{raw}"', readonly=True)
    _, data = box.uid("search", None, "ALL")
    have = {p.stem for p in target.iterdir()}
    new = [uid for uid in data[0].split() if uid.decode() not in have]
    for uid in new:
        _, msg = box.uid("fetch", uid, "(RFC822)")
        (target / f"{uid.decode()}.eml").write_bytes(msg[0][1])
    return len(new)
