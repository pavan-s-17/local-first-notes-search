import sys
from pathlib import Path
from localsearch import retrieve, connect, MODEL, MAX_DF, KW_WEIGHT

OS4, OS5 = "Module_4.pdf", "Module_5.pdf"
FA, TOC1 = "01_Module-1-Finite-Automata.txt", "01_TOC-Module-1.txt"
RE_A, RE_B = "01_Module-2.txt", "02_Module-2-Regular-Expressions.txt"
OPT, EXC, CACHE = "03_BCS402-Module-3.txt", "04_BCS402-Module-4.txt", "05_BCS402-Module-5.txt"

# (kind, query, acceptable files, phrase the correct chunk must contain)
TESTS = [
    # --- operating systems ---
    ("exact", "what is a dirty bit", [OS4], "dirty bit"),
    ("exact", "sector slipping", [OS5], "sector slipping"),
    ("exact", "demand paging basic idea", [OS4], "demand paging"),
    ("vague", "why does the system slow down when memory is full", [OS4], "thrashing"),
    ("vague", "where is the bootstrap program stored", [OS5], "bootstrap"),
    ("vague", "how do processes keep track of open files", [OS4, OS5], "file table"),
    ("vague", "how to choose which page to remove when no free frames", [OS4], "page replacement"),
    ("vague", "how to split frames among processes by size", [OS4], "allocation"),
    ("vague", "what happens when the OS reads a bad block", [OS5], "bad-sector"),
    ("vague", "what happens when a needed page is not in memory", [OS4], "page fault"),
    ("vague", "fork copies parent virtual address space", [OS5], "fork"),
    ("vague", "how does the system remember the current position in an open file", [OS4], "file pointer"),
    ("vague", "what happens when the working sets need more frames than are free", [OS4], "working set"),
    ("vague", "how can parent and child share pages after a fork until one writes", [OS4], "copy-on-write"),
    ("vague", "when do other users see the changes I make to a shared file", [OS4], "immediately visible"),
    ("vague", "difference between uniform and non uniform memory access", [OS4], "non-uniform"),
    # --- theory of computation ---
    ("exact", "pumping lemma", [RE_A, RE_B], "pumping lemma"),
    ("vague", "how do I prove a language is not regular", [RE_A, RE_B], "pumping lemma"),
    ("exact", "table-filling algorithm", [RE_A, RE_B], "filling"),
    ("vague", "states that no input string can tell apart", [RE_A, RE_B], "distinguishable"),
    ("exact", "kleene closure", [RE_A], "kleene closure"),
    ("vague", "how to convert a regular expression into an automaton", [RE_A, RE_B], "ε-nfa"),
    ("exact", "ECLOSE epsilon closure", [FA, TOC1], "eclose"),
    ("exact", "subset construction", [FA, TOC1], "subset construction"),
    ("vague", "why can a machine with finite states not count the zeros in 0^n 1^n", [RE_A], "track how many"),
    ("vague", "what does it mean when a DFA ends in a final state after the last input", [FA, TOC1], "accepted"),
    ("exact", "five-tuple notation for a DFA", [FA], "five-tuple"),
    ("vague", "which machine can follow several paths at the same time", [FA, TOC1], "several states at once"),
    ("vague", "why do search engines not use automata for the whole web", [FA, TOC1], "inverted index"),
    ("vague", "which regular expression operator is evaluated first, star or concatenation", [RE_A, RE_B], "precedence"),
    ("exact", "regular expression for strings that do not contain 001", [RE_A], "does not have 001"),
    ("vague", "how to build an automaton for the reverse of a language", [RE_A], "reverse all the arcs"),
    # --- microcontrollers: exceptions and firmware ---
    ("exact", "interrupt latency", [EXC], "interrupt latency"),
    ("exact", "vector table offset for IRQ", [EXC], "0x18"),
    ("vague", "how does the processor save its state when an interrupt occurs", [EXC], "spsr"),
    ("vague", "how does the bootloader hand control to the operating system", [EXC], "relinquish"),
    ("vague", "what happens if the interrupt stack overflows into the vector table", [EXC], "stack overflow"),
    ("exact", "SUBS pc, r14, #4", [EXC], "subs"),
    ("vague", "how does firmware find out which ARM core it is running on", [EXC], "coprocessor 15"),
    ("exact", "ELF image format for loading", [EXC], "executable and linking format"),
    ("vague", "why is FIQ faster than IRQ", [EXC], "banked"),
    # --- microcontrollers: C compilers ---
    ("exact", "loop unrolling", [OPT], "unroll"),
    ("vague", "why is counting down to zero faster in a loop", [OPT], "count down to zero"),
    ("exact", "pointer aliasing", [OPT], "aliasing"),
    ("vague", "how many function arguments can be passed in registers on ARM", [OPT], "four or fewer arguments"),
    ("vague", "why is unsigned better for division on ARM", [OPT], "unsigned types for division"),
    ("vague", "why does a char loop counter add an extra instruction", [OPT], "#0xff"),
    ("vague", "what happens when two pointers refer to the same memory location", [OPT], "alias"),
    ("exact", "volatile keyword for memory mapped peripherals", [OPT], "volatile"),
    ("vague", "why are functions with many arguments slower to call", [OPT], "five or more arguments"),
    # --- microcontrollers: caches ---
    ("vague", "two functions keep evicting each other from the cache", [CACHE], "thrashing"),
    ("vague", "how does the cache controller know if data is already in the cache", [CACHE], "cache hit"),
    ("exact", "set associative", [CACHE], "set associative"),
    ("exact", "write buffer coalescing", [CACHE], "coalescing"),
    ("vague", "write back versus write through", [CACHE], "writeback"),
    ("vague", "how are the lines divided in a four way 4KB cache", [CACHE], "64 lines"),
    ("vague", "why is a write through cache slower", [CACHE], "slower than a writeback"),
    ("vague", "where does a logical cache sit compared to the MMU", [CACHE], "logical cache"),
    ("exact", "spatial locality", [CACHE], "spatial locality"),
]

# Your own queries, same format. They are reported as a separate group.
MY_TESTS = [
]

METHODS = [
    ("semantic", "semantic", 0),
    ("keyword", "keyword", 0),
    ("hybrid", "hybrid", KW_WEIGHT),
]


def phrase_exists(files, phrase):
    con = connect()
    for path, text in con.execute("SELECT path, text FROM chunks"):
        if Path(path).name in files and phrase.lower() in text.lower():
            return True
    return False


def validate(tests):
    valid = []
    for t in tests:
        if phrase_exists(t[2], t[3]):
            valid.append(t)
        else:
            print(f"BAD TEST (phrase '{t[3]}' not found in {t[2]}): {t[1]}")
    return valid


def run(tests, mode, kw_weight, k=5):
    r1 = r5 = rr = 0.0
    missed = []
    for kind, query, files, phrase in tests:
        results = retrieve(query, k, mode, kw_weight)
        rank = None
        for i, (_, path, text) in enumerate(results):
            if Path(path).name in files and phrase.lower() in text.lower():
                rank = i + 1
                break
        if rank is None:
            missed.append(query)
        else:
            r5 += 1
            r1 += rank == 1
            rr += 1 / rank
    n = len(tests)
    return r1 / n, r5 / n, rr / n, missed


def report(title, tests, show_misses=False):
    if not tests:
        return
    print(f"\n=== {title} ({len(tests)} queries) ===")
    for label, mode, w in METHODS:
        a, b, c, missed = run(tests, mode, w)
        print(f"{label:9s} recall@1={a:.2f}  recall@5={b:.2f}  MRR={c:.2f}  missed={len(missed)}")
        if show_misses and label == "hybrid":
            for q in missed:
                print("     - missed:", q)


def show(query):
    for mode in ("keyword", "semantic", "hybrid"):
        print(f"\n{mode.upper()} top 5:")
        for s, p, t in retrieve(query, 5, mode, KW_WEIGHT):
            print(f"[{s:.4f}] {Path(p).name} | {t[:150]}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        show(" ".join(sys.argv[1:]))
        sys.exit()

    print(f"settings: model={MODEL.split('/')[-1]}  MAX_DF={MAX_DF}  hybrid keyword weight={KW_WEIGHT}")
    valid = validate(TESTS)
    mine = validate(MY_TESTS)
    report("all queries", valid, show_misses=True)
    report("exact-term queries", [t for t in valid if t[0] == "exact"])
    report("vague queries", [t for t in valid if t[0] == "vague"])
    report("YOUR queries", mine, show_misses=True)