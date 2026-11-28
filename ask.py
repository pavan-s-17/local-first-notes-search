import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from localsearch import retrieve

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA

# shortcuts for --in (tied to the file names in this docs folder, lowercase)
SUBJECTS = {
    "os": ["module_"],
    "toc": ["finite-automata", "01_module-2", "toc", "regular-expressions"],
    "micro": ["bcs402"],
}

SYSTEM = (
    "You answer questions using only the numbered excerpts from the user's study notes. "
    "Cite the excerpts you use like [1] or [2]. If the excerpts do not contain the answer, "
    "or are about a different topic or subject area than the question, say "
    "\"I can't find this in the notes\" instead of guessing. Be concise."
)


def call(path, payload=None, timeout=600):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def pick_model(name):
    if name:
        return name
    if os.environ.get("OLLAMA_MODEL"):
        return os.environ["OLLAMA_MODEL"]
    models = [m["name"] for m in call("/api/tags", timeout=10).get("models", [])]
    chat = [m for m in models if "embed" not in m.lower()]
    if not chat:
        sys.exit("Ollama is running but has no chat model. Run: ollama pull llama3.2:3b")
    return chat[0]


def in_scope(filename, scope):
    if not scope:
        return True
    parts = SUBJECTS.get(scope.lower(), [scope.lower()])
    return any(p in filename.lower() for p in parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--model", default=None)
    ap.add_argument("--in", dest="scope", default=None,
                    help="limit to a subject: os, toc, micro, or text from a file name")
    ap.add_argument("--show", action="store_true", help="print the retrieved excerpts")
    args = ap.parse_args()

    try:
        model = pick_model(args.model)
    except (urllib.error.URLError, ConnectionError, OSError):
        sys.exit(f"Can't reach Ollama at {OLLAMA}. Start the Ollama app (or run: ollama serve) and retry.")

    t0 = time.perf_counter()
    pool = retrieve(args.question, 200)   # hybrid search returns up to ~100 candidates
    results = [r for r in pool if in_scope(Path(r[1]).name, args.scope)][:args.k]
    t_search = time.perf_counter() - t0
    if not results:
        sys.exit("No matching notes. Check the --in value, or index first: python localsearch.py index .\\docs")

    excerpts = "\n\n".join(
        f"[{i}] ({Path(p).name}) {t}" for i, (_, p, t) in enumerate(results, 1))
    if args.show:
        print(excerpts + "\n")
    user_msg = f"Excerpts:\n{excerpts}\n\nQuestion: {args.question}"

    scope_note = f" (scope: {args.scope})" if args.scope else ""
    print(f"Asking {model}{scope_note} ...")
    t1 = time.perf_counter()
    try:
        reply = call("/api/chat", {
            "model": model,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": user_msg}],
            "stream": False,
            "options": {"temperature": 0.2},
        })
    except urllib.error.HTTPError as e:
        sys.exit(f"Ollama error {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    except (urllib.error.URLError, ConnectionError, OSError) as e:
        sys.exit(f"Ollama call failed: {e}")
    t_answer = time.perf_counter() - t1

    text = reply["message"]["content"].strip()
    print(f"\n{text}\n")

    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(results)})
    flat = text.lower().replace("\u2019", "'")
    refused = "can't find" in flat or "cannot find" in flat
    if cited:
        print("Sources:")
        for i in cited:
            print(f"  [{i}] {Path(results[i - 1][1]).name}")
    elif refused:
        print("Sources: none (the retrieved notes did not cover this question)")
    else:
        print("Sources: the model cited none; it was given:")
        for i, (_, p, _) in enumerate(results, 1):
            print(f"  [{i}] {Path(p).name}")
    print(f"\n(search {t_search:.1f}s incl. model load, answer {t_answer:.1f}s)")


if __name__ == "__main__":
    main()