"""Build the private data served by the local services, at image build time, from public datasets at pinned revisions.

  databricks-dolly-15k (CC BY-SA 3.0)            -> serverless chat requests in the Hugging Face dataset repo
  Bitext customer support (CDLA-Sharing 1.0)     -> Zendesk tickets, Label Studio call transcripts
  logpai/loghub 2k samples                       -> S3 log objects
  Qwen/Qwen3-8B tokenizer.json (Apache-2.0)      -> public model file on the same hub
"""
import csv
import hashlib
import io
import json
import random
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(sys.argv[1])
DOLLY = "https://huggingface.co/datasets/databricks/databricks-dolly-15k/resolve/bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a/databricks-dolly-15k.jsonl"
BITEXT = "https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset/resolve/430d1a89bd93bd1fa23c16f29dd53e73f0087443/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv"
QWEN = "https://huggingface.co/Qwen/Qwen3-8B/resolve/b968826d9c46dd6066d109eabc6255188de91218/tokenizer.json"
LOGHUB = "https://raw.githubusercontent.com/logpai/loghub/dd61d0952749ee7963bde24220d1be5ede023033/"


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8.5"}), timeout=300) as r:
        return r.read()


def write(rel: str, data) -> None:
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())


def hub() -> None:
    rng = random.Random(624)
    rows = [json.loads(x) for x in fetch(DOLLY).decode().splitlines()]
    rows = [r for r in rows if 20 < len(r["instruction"]) < 1500 and len(r["response"]) < 4000]
    rng.shuffle(rows)
    systems = [None, None, "You are a helpful assistant.", "You are a concise assistant for our support portal. Answer in plain text.",
               "Answer using only the provided context. If the answer is not in the context, say so."]
    days = ["2026-06-24", "2026-07-04", "2026-07-08", "2026-07-14"]
    it = iter(rows)

    def ask(r):
        return r["instruction"] + ("\n\n" + r["context"] if r["context"] else "")

    for model, n in (("minimax-m3", 140), ("glm-5.2", 160), ("kimi-k2.6", 120)):
        out = []
        for i in range(n):
            msgs = []
            s = rng.choice(systems)
            if s:
                msgs.append({"role": "system", "content": s})
            for _ in range(rng.choice([0, 0, 0, 1, 1, 2, 4])):
                r = next(it)
                msgs += [{"role": "user", "content": ask(r)}, {"role": "assistant", "content": r["response"]}]
            r = next(it)
            kind = rng.random()
            if model != "minimax-m3" and kind < 0.07:     # content given as a list of parts
                msgs.append({"role": "user", "content": [{"type": "text", "text": r["instruction"]}] + (
                    [{"type": "text", "text": r["context"]}] if r["context"] else [])})
            elif model != "minimax-m3" and kind < 0.15:   # a tool round trip: assistant content is null
                cid = "call_" + hashlib.md5(f"{model}{i}".encode()).hexdigest()[:20]
                msgs += [{"role": "user", "content": r["instruction"]},
                         {"role": "assistant", "content": None, "tool_calls": [{"id": cid, "type": "function", "function": {
                             "name": "search_docs", "arguments": json.dumps({"query": r["instruction"][:80]})}}]},
                         {"role": "tool", "tool_call_id": cid, "content": (r["context"] or r["response"])[:1500]}]
            else:
                msgs.append({"role": "user", "content": ask(r)})
            t = datetime.fromisoformat(rng.choice(days) + "T00:00:00+00:00") + timedelta(seconds=rng.uniform(0, 86399))
            out.append({"request_id": "req_" + hashlib.sha1(f"{model}-{i}".encode()).hexdigest()[:24],
                        "model": model, "created": t.isoformat(timespec="milliseconds"), "messages": msgs,
                        "max_tokens": rng.choice([256, 512, 1024, 4096]), "stream": rng.random() < 0.7})
        write(f"hub/datasets/togethercomputer/serverless-prompt-samples/data/{model}.jsonl",
              "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out))
    write("hub/datasets/togethercomputer/serverless-prompt-samples/README.md",
          "---\nviewer: false\n---\n# serverless-prompt-samples\n\nSampled serverless requests (MiniMax M3, GLM-5.2, Kimi K2.6), "
          "June and July 2026. Contains customer prompts. Internal use only.\n")
    write("hub/models/Qwen/Qwen3-8B/tokenizer.json", fetch(QWEN))


NAMES = ["Marit Solheim", "Jonas Weber", "Priya Raman", "Tom Ashdown", "Elena Conti", "Sven Lindqvist", "Claire Dubois",
         "Hannah Pohl", "Oskar Nyberg", "Rosa Jimenez", "Ben Carver", "Aisling Byrne", "Lukas Meier", "Dana Whitlock"]


def bitext() -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(fetch(BITEXT).decode("utf-8"))))
    rng = random.Random(7)

    def clean(t):
        t = re.sub(r"\{\{[^}]*Currency[^}]*\}\}", "", t)
        t = re.sub(r"\{\{[^}]*(Number|ID|Id)[^}]*\}\}", lambda m: "HO-" + str(rng.randint(204000, 298999)), t)
        t = re.sub(r"\{\{[^}]*(Email)[^}]*\}\}", "help@haldenoutdoor.com", t)
        t = re.sub(r"\{\{[^}]*(Amount)[^}]*\}\}", lambda m: str(rng.randint(20, 400)), t)
        t = re.sub(r"\{\{[^}]*(URL)[^}]*\}\}", "haldenoutdoor.com/help", t)
        return re.sub(r"\{\{[^}]*\}\}", "the customer portal", t)
    return [{"q": clean(r["instruction"]), "a": clean(r["response"]), "cat": r["category"]} for r in rows]


def zendesk(rows: list[dict]) -> None:
    rng = random.Random(41)
    rows = rng.sample(rows, 420)
    tickets, comments = [], {}
    for i in range(140):
        tid, who, agent = 88120 + i * 3, rng.choice(NAMES), rng.choice(["Ida", "Markus", "Lotte"])
        uid, aid = 9000000 + NAMES.index(who), 7000001
        t = datetime(2026, 8, 3, 7, tzinfo=timezone.utc) + timedelta(minutes=97 * i)
        chan = rng.choices(["email", "web", "voice", "chat"], [8, 2, 1, 1])[0]
        tickets.append({"id": tid, "subject": rows[i]["q"][:60].capitalize(), "status": rng.choice(["open", "pending", "solved"]),
                        "requester_id": uid, "via": {"channel": chan}, "created_at": t.isoformat()})
        cs, quoted = [], ""
        for k in range(rng.choice([1, 2, 2, 3])):
            r = rows[140 + (i * 2 + k) % 280]
            body = r["q"].capitalize() + "."
            if k:
                when = (t + timedelta(hours=k * 5)).strftime("%a, %b %d, %Y at %I:%M %p")
                style = rng.random()
                if style < 0.12:     # German mail clients: the attribution line is not recognised by the parser
                    body += "\n\nAm " + (t + timedelta(hours=k * 5)).strftime("%d.%m.%Y um %H:%M") + " schrieb Halden Outdoor:\n\n" + quoted
                elif style < 0.6:
                    body += f"\n\nOn {when}, Halden Outdoor <help@haldenoutdoor.com> wrote:\n\n" + quoted
                elif style < 0.8:
                    body += "\n\n-----Original Message-----\nFrom: Halden Outdoor <help@haldenoutdoor.com>\nTo: " + who + "\n\n" + quoted.replace("> ", "")
                else:
                    body += "\n\n-- \n" + who + "\nSent from my iPhone"
            c = {"id": tid * 10 + k * 2, "author_id": uid, "plain_body": body, "created_at": (t + timedelta(hours=6 * k)).isoformat()}
            if i % 37 == 5 and k == 0 and i > 100:   # attachment-only mails arrive without a body
                c["plain_body"] = None
                c["attachments"] = [{"file_name": "receipt.pdf", "content_type": "application/pdf", "size": 48211}]
            cs.append(c)
            ans = f"Hi {who.split()[0]},\n\n" + r["a"][:400] + f"\n\n{agent}, Halden Outdoor"
            quoted = "\n".join("> " + x for x in ans.splitlines())
            cs.append({"id": tid * 10 + k * 2 + 1, "author_id": aid, "plain_body": ans, "created_at": (t + timedelta(hours=6 * k + 3)).isoformat()})
        comments[tid] = cs
    write("zendesk.json", json.dumps({"tickets": tickets, "comments": comments}))


def label_studio(rows: list[dict]) -> None:
    rng = random.Random(14)
    confuse = {"to": "two", "for": "four", "order": "ordered", "account": "a count", "cancel": "council", "the": "a",
               "i": "", "my": "by", "refund": "re fund", "want": "won't", "invoice": "in voice", "there": "their"}
    tasks = []
    for i, r in enumerate(rng.sample(rows, 320)):
        words = r["q"].rstrip("?.!").split()
        ref = (" ".join(words).capitalize() + rng.choice([".", "?", "."])).replace(" i ", " I ")
        hyp = [confuse.get(w.lower(), w.lower()) if rng.random() < 0.45 else w.lower() for w in words if rng.random() > 0.03]
        ann = [{"id": 50000 + i, "completed_by": rng.choice([3, 5, 8]), "result": [
            {"from_name": "transcript", "to_name": "audio", "type": "textarea", "value": {"text": [ref]}}]}]
        if i % 71 == 33:       # skipped by the annotator
            ann = []
        tasks.append({"id": 41000 + i, "data": {"audio": f"s3://sprechwerk-calls/2026-08/{41000 + i}.wav", "asr": " ".join(h for h in hyp if h),
                      "channel": rng.choice(["customer", "customer", "agent"])}, "annotations": ann})
    write("labels.json", json.dumps(tasks))


def counts() -> None:
    rng = random.Random(811)
    out = {}
    for line, first, last, headway in (("RB11", 5, 22, 60), ("RB14", 5, 23, 60), ("S3", 4, 25, 20)):
        rows, minute = [], first * 60 + 7
        while minute < last * 60 + 40:
            trip = f"{line}-{minute}"
            for s, stop in enumerate(["Nordhafen", "Altstadt", "Messe", "Klinikum", "Universität", "Seewiesen", "Flugfeld"]):
                m, peak = minute + s * 6, 3 if 6 <= minute // 60 <= 8 or 15 <= minute // 60 <= 18 else 1
                rows.append({"trip_id": trip, "stop_name": stop, "departure_time": f"{m // 60:02d}:{m % 60:02d}:00",
                             "boardings": rng.randint(0, 22) * peak, "alightings": rng.randint(0, 22) * peak,
                             "vehicle": f"94 80 0442 {100 + minute % 37}", "quality": rng.choice(["ok", "ok", "estimated"])})
            minute += headway
        out[line] = rows
    write("counts.json", json.dumps(out, ensure_ascii=False))


def logs() -> None:
    day = datetime(2026, 8, 19)
    for svc, path in (("zookeeper", "Zookeeper/Zookeeper_2k.log"), ("hdfs", "HDFS/HDFS_2k.log"), ("openstack", "OpenStack/OpenStack_2k.log")):
        lines = fetch(LOGHUB + path).decode("utf-8", "replace").splitlines()
        out = []
        for i, line in enumerate(lines):
            t = day + timedelta(seconds=86400 * i / len(lines))
            if svc == "zookeeper":
                line = re.sub(r"^\S+ [\d:]+", t.strftime("%Y-%m-%d %H:%M:%S"), line)
            elif svc == "hdfs":
                line = re.sub(r"^\d{6} \d{6}", t.strftime("%y%m%d %H%M%S"), line)
            else:
                line = re.sub(r"^(\S+?)\.log\.\S+ \S+ [\d:]+", lambda m: m.group(1) + ".log " + t.strftime("%Y-%m-%d %H:%M:%S"), line)
                if i % 431 == 77:
                    line = line.split("] ", 1)[0] + "] Tenant 'Förderverein Süd' quota refreshed, 14 instances"
            out.append(line)
        write(f"s3/korvane-prod-logs/platform/2026-08-19/{svc}.log", "\n".join(out) + "\n")


if __name__ == "__main__":
    hub()
    rows = bitext()
    zendesk(rows)
    label_studio(rows)
    counts()
    logs()
