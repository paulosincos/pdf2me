"""Measures the image pre-triage against the user's hand triage.

    python tools/measure_images.py import-labels "<folder>/_rotulos.csv"
    python tools/measure_images.py measure [--books CP,AN] [--losses] [--set PARAM=VALUE]

``import-labels`` copies the labels to tests/reference/images/labels.csv (out
of git: book data), box converted to points with the origin at the bottom
left. The labels were made with PyMuPDF: their hash does not match ours, so
an image joins a label by book, PDF page of the first use and pixel size
(sides sorted: the label size is as drawn); the box breaks ties.

``measure`` runs the inventory and the pre-triage of every book and prints,
per book: kept by the user, found (``keep`` or ``doubt``), extra (``keep``
but discarded by the user), precision of ``keep`` and the losses by reason.
Labels are listed by printed page = PDF page - 2 (all six books).
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LABELS = ROOT / "tests" / "reference" / "images" / "labels.csv"
PDFS = ROOT / "sample_pdfs"

BOOKS = {   # code -> PDF in sample_pdfs/ (README.md, "Test books")
    "CP": "Deadlands - Compêndio (SWADE) (+).pdf",
    "AN": "Deadlands - The Abominable - Northwest.pdf",
    "IPA": "Deadlands - Hell on the High Plains.pdf",
    "DL": "Deadlands - Livro de Regras (SWADE) (+).pdf",
    "SW": "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf",
    "HHH": "Deadlands - Horror_at_Headstone_Hill.pdf",
    "HPI": "Deadlands HHH Players Introduction.pdf",
    "LC": "Crônicas do Lago Crater.pdf",
}
OFFSET = 2


def import_labels(source: Path) -> None:
    import pypdfium2 as pdfium
    rows = list(csv.DictReader(open(source, encoding="utf-8-sig"), delimiter=";"))
    heights = {}
    out = []
    for r in rows:
        book = r["livro"]
        pdf_page = int(r["pagina_livro"]) + OFFSET
        if book not in heights:
            doc = pdfium.PdfDocument(str(PDFS / BOOKS[book]))
            heights[book] = [doc[k].get_size()[1] for k in range(len(doc))]
        h = heights[book][pdf_page - 1]
        x0, y0, x1, y1 = (float(r[k]) for k in ("x0", "y0", "x1", "y1"))
        out.append({"book": book, "pdf_page": pdf_page, "width": int(r["largura"]),
                    "height": int(r["altura"]), "x0": round(x0, 1), "y0": round(h - y1, 1),
                    "x1": round(x1, 1), "y1": round(h - y0, 1), "uses": int(r["usos"]),
                    "kept": int(r["mantida"]), "file": r["arquivo"]})
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    with open(LABELS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter=";")
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} labels -> {LABELS.relative_to(ROOT)}")


def load_labels() -> dict:
    if not LABELS.is_file():
        sys.exit(f"labels missing: {LABELS} (run import-labels)")
    by_book = collections.defaultdict(list)
    for r in csv.DictReader(open(LABELS, encoding="utf-8"), delimiter=";"):
        r["pdf_page"], r["kept"] = int(r["pdf_page"]), int(r["kept"])
        r["size"] = tuple(sorted((int(r["width"]), int(r["height"]))))
        r["box"] = tuple(float(r[k]) for k in ("x0", "y0", "x1", "y1"))
        by_book[r["book"]].append(r)
    return by_book


def _distance(a, b) -> float:
    return sum(abs(x - y) for x, y in zip(a, b))


def join(labels, inv) -> dict:
    """{label index: image id} by first page and sorted size; the box breaks ties."""
    by_key = collections.defaultdict(list)
    for image in inv.images.values():
        by_key[(image.first.page, tuple(sorted((image.width, image.height))))].append(image)
    out, used = {}, set()
    for k, r in enumerate(labels):
        options = [im for im in by_key.get((r["pdf_page"], r["size"]), []) if im.id not in used]
        if options:
            best = min(options, key=lambda im: _distance(im.first.box, r["box"]))
            out[k] = best.id
            used.add(best.id)
    return out


def measure(books, params, show_losses) -> dict:
    from pdf2md.images.triage import pretriage
    from pdf2md.pdf.images import Inventory
    labels = load_labels()
    total = collections.Counter()
    losses_all = collections.Counter()
    for book in books:
        rows = labels.get(book)
        if not rows:
            print(f"{book}: no labels")
            continue
        inv = Inventory(PDFS / BOOKS[book])
        decisions = pretriage(inv, **params)
        joined = join(rows, inv)
        c = collections.Counter()
        losses = collections.defaultdict(list)
        extras = collections.defaultdict(list)
        for k, r in enumerate(rows):
            name = Path(r["file"]).stem
            iid = joined.get(k)
            d = decisions.get(iid) if iid else None
            decision, reason = (d.decision, d.reason) if d else ("missing", "not in the inventory")
            c[f"{decision}/{r['kept']}"] += 1
            if r["kept"]:
                c["kept"] += 1
                if decision in ("keep", "doubt"):
                    c["found"] += 1
                else:
                    losses[reason].append(name)
            elif decision == "keep":
                extras[reason].append(name)
            if decision == "keep":
                c["keep"] += 1
                c["keep ok"] += r["kept"]
        prec = c["keep ok"] / c["keep"] if c["keep"] else 0
        print(f"{book}: kept {c['kept']} | found {c['found']} ({100 * c['found'] / max(1, c['kept']):.0f}%) | "
              f"keep {c['keep']} (precision {100 * prec:.0f}%) | doubt {c['doubt/1'] + c['doubt/0']} "
              f"(kept {c['doubt/1']}, discarded {c['doubt/0']}) | extra keep {c['keep/0']} | "
              f"not joined {len(rows) - len(joined)}")
        for reason, names in sorted(losses.items(), key=lambda x: -len(x[1])):
            losses_all[reason] += len(names)
            if show_losses:
                print(f"    LOST {len(names):3} {reason}: {' '.join(names[:12])}")
        if show_losses:
            for reason, names in sorted(extras.items(), key=lambda x: -len(x[1])):
                print(f"    EXTRA {len(names):3} {reason}: {' '.join(names[:12])}")
        total.update(c)
        inv.close()
    prec = total["keep ok"] / total["keep"] if total["keep"] else 0
    print(f"TOTAL: kept {total['kept']} | found {total['found']} "
          f"({100 * total['found'] / max(1, total['kept']):.1f}%) | keep {total['keep']} "
          f"(precision {100 * prec:.1f}%) | doubt kept {total['doubt/1']} discarded {total['doubt/0']} "
          f"| extra keep {total['keep/0']}")
    if losses_all:
        print("losses:", dict(losses_all.most_common()))
    return total


def dump_features(books, target: Path) -> None:
    """CSV with the features and the label of every labelled image."""
    from pdf2md.images.triage import pretriage
    from pdf2md.pdf.images import Inventory
    labels = load_labels()
    rows = []
    for book in books:
        inv = Inventory(PDFS / BOOKS[book])
        decisions = pretriage(inv)
        for k, iid in join(labels[book], inv).items():
            r = labels[book][k]
            rows.append({"book": book, "name": Path(r["file"]).stem, "kept": r["kept"],
                         **{key: (round(v, 3) if isinstance(v, float) else v)
                            for key, v in decisions[iid].features.items()}})
        inv.close()
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("book", "name", "kept"), k))
    with open(target, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {target}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    i = sub.add_parser("import-labels")
    i.add_argument("csv", type=Path)
    m = sub.add_parser("measure")
    m.add_argument("--books", default="CP,AN,IPA,DL,SW,HHH")
    m.add_argument("--losses", action="store_true")
    m.add_argument("--set", action="append", default=[], metavar="PARAM=VALUE")
    fe = sub.add_parser("features")
    fe.add_argument("output", type=Path)
    fe.add_argument("--books", default="CP,AN,IPA,DL,SW,HHH")
    args = ap.parse_args(argv)
    if args.command == "features":
        dump_features(args.books.split(","), args.output)
        return 0
    if args.command == "import-labels":
        import_labels(args.csv)
        return 0
    params = {}
    for item in args.set:
        key, _, value = item.partition("=")
        try:
            params[key] = json.loads(value)
        except json.JSONDecodeError:
            params[key] = value
    measure(args.books.split(","), params, args.losses)
    return 0


if __name__ == "__main__":
    sys.exit(main())
