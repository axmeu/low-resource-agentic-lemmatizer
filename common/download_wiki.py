import bz2
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ElementTree

from common.data import ROOT, hidden_path, read_json, tokenize

URL = os.environ.get("WIKI_DUMP_URL", "https://dumps.wikimedia.org/wowiki/20261101/wowiki-20261101-pages-articles.xml.bz2")
DUMP = ROOT / "raw" / "wiki" / "wowiki.xml.bz2"
OUT = ROOT / "data" / "wolof" / "external.json"


def clean(text):
    text = html.unescape(text)
    text = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref[^>]*>.*?</ref>", " ", text, flags=re.DOTALL)
    for pattern in (r"\{\{[^{}]*\}\}", r"\{\|(?:(?!\{\|).)*?\|\}"):
        count = 1
        while count:
            text, count = re.subn(pattern, " ", text, flags=re.DOTALL)
    text = re.sub(r"\[\[[^\[\]|]*:(?:[^\[\]]|\[\[[^\[\]]*\]\])*\]\]", " ", text)
    text = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s*([^\]]*)\]|https?://\S+", r"\1", text)
    return re.sub(r"<[^>]+>|'{2,}", "", text)


def sentences_of(text):
    for line in clean(text).split("\n"):
        line = line.strip()
        if not line or line[0] in "=|!{}*#:;_":
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if len(tokenize(sentence)) >= 5:
                yield " ".join(sentence.split())


def articles(path):
    with bz2.open(path, "rb") as handle:
        namespace = None
        for _, element in ElementTree.iterparse(handle):
            tag = element.tag.rsplit("}", 1)[-1]
            if tag == "ns":
                namespace = element.text
            elif tag == "text" and namespace == "0":
                yield element.text or ""
            elif tag == "page":
                element.clear()


def main():
    DUMP.parent.mkdir(parents=True, exist_ok=True)
    if not DUMP.exists():
        request = urllib.request.Request(URL, headers={"User-Agent": "spelll-student-project/1.0"})
        with urllib.request.urlopen(request, timeout=300) as response:
            DUMP.write_bytes(response.read())
    test = {tuple(tokenize(s["text"])) for s in read_json(hidden_path("wolof"))}
    kept = {}
    removed = 0
    for article in articles(DUMP):
        if article.lstrip().upper().startswith("#REDIRECT"):
            continue
        for sentence in sentences_of(article):
            key = tuple(tokenize(sentence))
            if key in test:
                removed += 1
            else:
                kept.setdefault(key, sentence)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(list(kept.values()), ensure_ascii=False), encoding="utf-8")
    print(f"external sentences: {len(kept)}, removed because identical to a test sentence: {removed}")


if __name__ == "__main__":
    main()