#!/usr/bin/env python3
"""Mites on photos that others send by mail: fetch, count, answer, clean up. Started by hand or by an AI assistant that never sees the text of the mails.

  mail.py zaehlen 'imap://...INBOX%3E123'       photos of the mail -> container without internet -> counts (never prints the text of the mail)
  mail.py zaehlen 20261230181009 --eml DATEI    the same with a mail saved as a file, any number as its name
  mail.py nochmal 123 --ausschnitt 1=0,0,.93,.95  count again, only inside this part of photo 1 (fractions: left, top, right, bottom)
  mail.py antwort 123 [--summe] [--ohne 3] [--senden [--neu]]   standard answer with the marked photos; without --senden only shown
  mail.py weg 123                                delete all working copies
The mail itself stays untouched, it is only read. Address, signature and more come from ~/.config/varroa-zaehlservice/config.yaml, see README."""
import argparse, email, email.policy, email.utils, imaplib, json, re, shutil, subprocess, sys, urllib.parse
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent
CONF = yaml.safe_load((Path.home() / ".config/varroa-zaehlservice/config.yaml").read_text())
ADDRESS = CONF["address"].lower()
SOURCE = "https://github.com/Jensimogit/varroa-zaehler"      # whoever changes the code names the own copy in the config (AGPL)
WORK = Path.home() / ".cache/varroa-zaehlservice"
KNOWN = Path.home() / ".config/varroa-zaehlservice/bekannt.txt"
MOST, LARGEST = 8, 40_000_000
TEXT = """Servus,

danke für {fotos}! Das Programm hat gezählt:

{zahlen}

Jede erkannte Milbe hat im angehängten Bild einen grünen Rahmen. Gerne Rückmeldung, ob du noch viele nicht gezählte Varroen findest. Bei wenigen Milben (unter etwa 50) zählt das Modell schlechter.

Dein Beitrag hilft mir, die Brauchbarkeit des Zähl-Modells zu prüfen.

So klappt es am besten:
- Windel möglichst weiß und matt, guter Kontrast, wenig Gemüll
- Foto gerade von oben, scharf, ohne Blitz und Schatten, in Originalgröße
- Pro Mail nur ein Volk: ein Bild der ganzen Windel oder vier Bilder. Dafür die Windel mit zwei Linien in vier Felder teilen, je Feld ein Bild, Außenkanten und Linien ganz sichtbar. Die vier Felder werden zusammengezählt.
- Volk und Datum in den Betreff, er kommt in der Antwort zurück

Viele Grüße
{name}

--
Deine Mail wird von Hand gelöscht. Die erzeugten Bilder hebe ich bis zur Bewertung des Modells auf, sie enthalten keine Metadaten oder GPS-Daten. Verarbeitet wird die Mail mit der KI Claude von Anthropic, der Text wird dabei nicht ausgewertet. Die Milben zählt ein spezialisiertes KI-Modell auf meinem eigenen Server: VarroDetector der Universitäten Saragossa und La Rioja
https://github.com/jodivaso/varrodetector
Studie: https://www.mdpi.com/2077-0472/15/9/969
Quellcode dieser Zählung: {source}
"""


def known():
    """addresses the owner has agreed to; the mail server does not check whether a sender is genuine"""
    return set(KNOWN.read_text().split()) if KNOWN.exists() else set()


def folder(uid):
    if not re.fullmatch(r"\d+", uid):
        sys.exit("UID ist keine Zahl")
    return WORK / uid


def fetch(link):
    m = re.search(r"fetch>UID>/?(.+)>(\d+)", urllib.parse.unquote(link))
    if not m:
        sys.exit("Kein Thunderbird-Link auf eine Mail (imap://…/fetch>UID>/Ordner>Nummer)")
    box, uid = m.groups()
    c = yaml.safe_load((Path.home() / ".usermail.yaml").read_text())["imap"]
    with imaplib.IMAP4_SSL(c["host"], c["port"]) as i:
        i.login(c["user"], c["password"])
        if i.select('"' + box.replace('"', "") + '"', readonly=True)[0] != "OK":
            sys.exit("Ordner nicht gefunden")
        data = i.uid("fetch", uid, "(BODY.PEEK[])")[1]
    if not data or not isinstance(data[0], tuple):
        sys.exit("Mail nicht gefunden, vielleicht verschoben oder gelöscht")
    return uid, data[0][1]


def take(uid, raw):
    m = email.message_from_bytes(raw, policy=email.policy.default)
    to = [a.lower() for _, a in email.utils.getaddresses([str(v) for h in ("To", "Cc", "Delivered-To", "X-Original-To") for v in m.get_all(h, [])])]
    if ADDRESS not in to:
        sys.exit(f"Nicht an {ADDRESS} gerichtet: kein Auftrag für die Zählung")
    sender = email.utils.parseaddr(str(m.get("From", "")))[1].lower()
    if not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]+", sender) or re.match(r"(no-?reply|mailer-daemon|postmaster|bounce)", sender) \
            or str(m.get("Auto-Submitted", "no")).lower() != "no" or m.get("List-Id") or str(m.get("Precedence", "")).lower() in ("bulk", "list", "junk"):
        sys.exit("Automatische Mail oder unbrauchbarer Absender: keine Antwort")
    w = folder(uid)
    shutil.rmtree(w, ignore_errors=True)
    (w / "in").mkdir(parents=True, mode=0o700)
    n = 0
    for p in m.walk():
        if p.is_multipart() or not (p.get_content_maintype() == "image" or re.search(r"\.(jpe?g|png|heic|heif)$", p.get_filename() or "", re.I)):
            continue
        b = p.get_payload(decode=True) or b""
        if n < MOST and 50_000 < len(b) <= LARGEST:
            n += 1
            (w / "in" / f"{n}.bin").write_bytes(b)
    subject = " ".join(str(m.get("Subject", "")).split())[:150]
    info = {"an": sender, "betreff": subject if re.match(r"(re|aw):", subject, re.I) else "Re: " + (subject or "Milbenzählung"), "message_id": str(m.get("Message-ID", "")).strip()}
    (w / "mail.json").write_text(json.dumps(info))
    if not n:
        sys.exit("Keine Fotos im Anhang")
    print(f"Mail {uid} von {sender}, {n} Bilder, Adresse {'bekannt' if sender in known() else 'NEU: vor dem Senden nachfragen'}")


def count(uid, crops):
    w = folder(uid)
    shutil.rmtree(w / "out", ignore_errors=True)
    (w / "out").mkdir()
    subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "200",
                    "--cpus", "4", "--memory", "3g", "--tmpfs", "/tmp", "--user", "1000:1000", "-e", "CROPS=" + json.dumps(crops), "-v", f"{w}/in:/in:ro",
                    "-v", f"{w}/out:/out", "-v", f"{HERE}/bild.py:/bild.py:ro", "--entrypoint", "python3", CONF.get("image", "varroa-zaehler"), "/bild.py"],
                   check=True, stderr=subprocess.DEVNULL, timeout=600)
    for r in json.loads((w / "out/ergebnis.json").read_text()):
        print(f"Foto {r['foto']}: " + (f"{r['milben']} Milben, Milbe {r['milbe_breit'] or '?'} Punkte breit, {r['pixel'][0]} × {r['pixel'][1]}" if "milben" in r else "nicht gezählt, " + r["fehler"]))
    print("Bilder:", w / "out")


def answer(uid, total, without, send, new):
    w = folder(uid)
    info = json.loads((w / "mail.json").read_text())
    good = [r for r in json.loads((w / "out/ergebnis.json").read_text()) if "milben" in r and r["foto"] not in without]
    if not good:
        sys.exit("Kein gezähltes Foto")
    if (w / "gesendet").exists():
        sys.exit("Schon beantwortet")
    lines = [("" if len(good) == 1 else f"Foto {r['foto']}: ") + f"{r['milben']} Milben" for r in good]
    whole = sum(r["milben"] for r in good)
    if total:
        lines.append(f"Zusammen: {whole} Milben")
    text = TEXT.format(fotos="das Foto" if len(good) == 1 else "die Fotos", zahlen="\n".join(lines), name=CONF["name"],
                       source=CONF.get("source", SOURCE))
    cmd = ["usermail", "--to", info["an"], "-s", info["betreff"], "-b", text, "--no-bcc"]
    if re.fullmatch(r"<[^<>\s]+>", info["message_id"]):
        cmd += ["--in-reply-to", info["message_id"]]
    for r in good:
        cmd += ["-a", str(w / "out" / f"{r['foto']}_milben.jpg")]
    if not send:
        return print(f"ENTWURF an {info['an']}, Betreff wie in der Mail, Anhang: {', '.join(r['foto'] + '_milben.jpg' for r in good)}\n\n{text}")
    if info["an"] not in known():
        if not new:
            sys.exit(f"{info['an']} ist neu: erst nachfragen, dann mit --neu")
        KNOWN.parent.mkdir(parents=True, exist_ok=True)
        with KNOWN.open("a") as f:
            f.write(info["an"] + "\n")
    subprocess.run(cmd, check=True)
    (w / "gesendet").touch()
    print("Gesendet an", info["an"])


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("was", choices=["zaehlen", "nochmal", "antwort", "weg"])
p.add_argument("mail", help="Thunderbird-Link, danach die Nummer der Mail")
p.add_argument("--ausschnitt", action="append", default=[])
p.add_argument("--summe", action="store_true")
p.add_argument("--ohne", action="append", default=[])
p.add_argument("--senden", action="store_true")
p.add_argument("--neu", action="store_true", help="der neuen Adresse wurde zugestimmt")
p.add_argument("--eml", help="Mail als Datei statt aus dem Postfach")
a = p.parse_args()
if a.was == "zaehlen":
    uid, raw = (a.mail, Path(a.eml).read_bytes()) if a.eml else fetch(a.mail)
    take(uid, raw)
    count(uid, {})
elif a.was == "nochmal":
    count(a.mail, {k: [float(x) for x in v.split(",")] for k, v in (c.split("=") for c in a.ausschnitt)})
elif a.was == "antwort":
    answer(a.mail, a.summe, a.ohne, a.senden, a.neu)
else:
    shutil.rmtree(folder(a.mail), ignore_errors=True)
    print("Arbeitskopien gelöscht")
