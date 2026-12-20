"""Run EmailReplyParser over the tickets of a Zendesk view and report replies with leftover quoted text.

    python scripts/ticket_check/check_tickets.py [--settings scripts/ticket_check/settings.toml]
"""
import argparse
import sys
import tomllib
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from email_reply_parser import EmailReplyParser  # noqa: E402


def session(cfg):
    s = requests.Session()
    s.auth = (cfg["email"] + "/token", cfg["api_token"])
    s.headers["Accept"] = "application/json"
    return s


def get(s, cfg, path, **params):
    resp = s.get(cfg["base_url"] + path, params=params, timeout=cfg["timeout_s"])
    resp.raise_for_status()
    return resp.json()


def tickets(s, cfg):
    page = get(s, cfg, "/api/v2/views/%d/tickets.json" % cfg["view_id"])
    for ticket in page["tickets"]:
        yield ticket


def replies(s, cfg, ticket):
    comments = get(s, cfg, "/api/v2/tickets/%d/comments.json" % ticket["id"])["comments"]
    for comment in comments:
        if comment["author_id"] == ticket["requester_id"]:
            yield comment


def check(body, rules):
    reply = EmailReplyParser.parse_reply(body)
    problems = [marker for marker in rules["leftovers"] if marker in reply]
    if len(reply.strip()) < rules["min_reply_chars"]:
        problems.append("empty reply")
    return reply, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", default=str(Path(__file__).with_name("settings.toml")))
    args = parser.parse_args()
    settings = tomllib.loads(Path(args.settings).read_text())
    zd, rules, output = settings["zendesk"], settings["check"], settings["output"]

    s = session(zd)
    seen = bad = 0
    for ticket in tickets(s, zd):
        if ticket["via"]["channel"] in rules["ignore_channels"]:
            continue
        for comment in replies(s, zd, ticket):
            seen += 1
            reply, problems = check(comment["plain_body"].replace("&nbsp;", " "), rules)
            if problems:
                bad += 1
                if bad <= output["show"]:
                    print("#%d %s: %s" % (ticket["id"], ", ".join(problems), reply[:output["width"]].replace("\n", " | ")))
    print("%d replies checked, %d with leftovers" % (seen, bad))


if __name__ == "__main__":
    main()
