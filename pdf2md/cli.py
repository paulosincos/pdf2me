"""Command line.

    python -m pdf2md convert BOOK.pdf [-o DIR] [--pages A-B] [options]
    python -m pdf2md post BOOK.md --pdf BOOK.pdf [-o OUT.md] [options]
    python -m pdf2md profile BOOK.pdf [--save]
    python -m pdf2md images review BOOK.pdf [-o DIR] [--only-doubt]   # review folder, no Docling
    python -m pdf2md images extract BOOK.pdf OUT.md [--only NAME ...] [--image-format F]
    python -m pdf2md steps                  # steps, parameters and defaults
    python -m pdf2md config [options]       # final config, as JSON

Options shared by convert/post/config:
    --config FILE|NAME       config JSON (default: configs/default.json)
    --offset N|auto          PDF page - printed page (default: config "offset", else 0)
    --set STEP.PARAM=VALUE   step parameter (VALUE parsed as JSON)
    --enable STEP / --disable STEP
    --engine-set PARAM=VALUE engine parameter
    --service SECTION.KEY=VALUE   e.g. ollama.model=gemma:gen, images.mode=ocr, llm.translate=claude_cli
    --images auto|ocr|model  shortcut for --service images.mode=...
    --provider ollama|claude_cli  shortcut for --service llm.provider=... (every use without its own)
    --model NAME             model of the provider of --provider (else of services.llm.provider)
    --report review|all      report verbosity (default: config "report.level", else review)

Images (convert): --image-review auto|manual|doubt, --image-format webp|preserve,
--webp-quality N (shortcuts for --set collect_images.PARAM=VALUE; README.md, "Images").
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import config as config_mod
from .config import ConfigError
from .context import Context
from .llm import PROVIDERS, LLMError
from .step import PHASES, REGISTRY


def _common(p, config="default"):
    p.add_argument("--config", default=config)
    p.add_argument("--offset")
    p.add_argument("--set", action="append", default=[], metavar="STEP.PARAM=VALUE")
    p.add_argument("--enable", action="append", default=[], metavar="STEP")
    p.add_argument("--disable", action="append", default=[], metavar="STEP")
    p.add_argument("--engine-set", action="append", default=[], metavar="PARAM=VALUE")
    p.add_argument("--service", action="append", default=[], metavar="SECTION.KEY=VALUE")
    p.add_argument("--images", choices=("auto", "ocr", "model"))
    p.add_argument("--provider", choices=PROVIDERS)
    p.add_argument("--model")
    p.add_argument("--report", choices=("review", "all"),
                   help="report: only the [REVIEW] items (default) or every change")


def build_parser():
    parser = argparse.ArgumentParser(prog="pdf2md", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("convert", help="converts a PDF")
    c.add_argument("pdf", type=Path)
    c.add_argument("-o", "--output-dir", type=Path)
    c.add_argument("--pages", help="PDF page range, e.g. 20-45")
    c.add_argument("--image-review", choices=("auto", "manual", "doubt"),
                   help="auto: accept the pre-triage; manual/doubt: write the review folder and stop")
    c.add_argument("--image-format", choices=("webp", "preserve"))
    c.add_argument("--webp-quality", type=int)
    _common(c)
    p = sub.add_parser("post", help="only post-processes an already converted Markdown")
    p.add_argument("markdown", type=Path)
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("-o", "--output", type=Path)
    _common(p)
    f = sub.add_parser("profile", help="quick survey of the PDF (pypdf only)")
    f.add_argument("pdf", type=Path)
    f.add_argument("--save", nargs="?", const="", metavar="DIR",
                   help="writes <name>.profile.txt (next to the PDF or in DIR)")
    g = sub.add_parser("glossary", help="EN->PT glossary from pairs of converted books")
    g.add_argument("pairs", type=Path, help="JSON with the book pairs (README.md, Glossary)")
    g.add_argument("-o", "--output", type=Path, default=Path("glossary/glossary.tsv"))
    g.add_argument("--config", default="default")
    g.add_argument("--service", action="append", default=[], metavar="glossary.KEY=VALUE")
    t = sub.add_parser("translate", help="translates an already converted Markdown (EN->PT) with the glossary")
    t.add_argument("markdown", type=Path)
    t.add_argument("-o", "--output", type=Path, help="default: <name>.pt.md next to the original")
    t.add_argument("--glossary", type=Path, help="default: glossary/glossary.tsv")
    t.add_argument("--pages", help="only printed pages A-B, e.g. 10-20")
    t.add_argument("--include-proposed", action="store_true",
                   help="also uses the glossary's 'proposed' terms")
    t.add_argument("--no-cache", action="store_true")
    t.add_argument("--side-by-side", action="store_true", help="also writes <name>.side-by-side.md")
    _common(t, config="translate")
    im = sub.add_parser("images", help="image review folder and images-only re-extraction")
    isub = im.add_subparsers(dest="images_command", required=True)
    r = isub.add_parser("review", help="writes the review folder of the images (no Docling)")
    r.add_argument("pdf", type=Path)
    r.add_argument("-o", "--output-dir", type=Path)
    r.add_argument("--pages", help="PDF page range, e.g. 20-45")
    r.add_argument("--only-doubt", action="store_true", help="only the images in doubt")
    r.add_argument("--all", action="store_true", help="also the images already decided")
    _common(r)
    x = isub.add_parser("extract", help="redoes the image files of a conversion (text untouched)")
    x.add_argument("pdf", type=Path)
    x.add_argument("markdown", type=Path)
    x.add_argument("--only", nargs="+", metavar="NAME", help="image names, e.g. p047-01")
    x.add_argument("--image-format", choices=("webp", "preserve"))
    x.add_argument("--webp-quality", type=int)
    x.add_argument("--dry-run", action="store_true")
    sub.add_parser("steps", help="lists the steps and their parameters")
    k = sub.add_parser("config", help="prints the final config (with extends and overrides)")
    _common(k)
    return parser


def _parse_pairs(items, what):
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep:
            raise ConfigError(f"{what} expects KEY=VALUE, got {item!r}")
        try:
            out[key] = json.loads(value)
        except json.JSONDecodeError:
            out[key] = value
    return out


def _load_config(args, engine=None, engine_params=None):
    cfg = config_mod.load(args.config)
    for flag, param in (("image_review", "review"), ("image_format", "image_format"),
                        ("webp_quality", "webp_quality")):
        value = getattr(args, flag, None)
        if value is not None:
            args.set = list(args.set) + [f"collect_images.{param}={json.dumps(value)}"]
    services = list(args.service)
    if args.images:
        services.append(f"images.mode={args.images}")
    if args.provider:
        services.append(f"llm.provider={args.provider}")
    params = {**_parse_pairs(args.engine_set, "--engine-set"), **(engine_params or {})}
    cfg = config_mod.apply_overrides(cfg, sets=args.set, enable=args.enable, disable=args.disable,
                                     engine=engine, engine_params=params, services=services)
    from .services import resolve
    if args.model:
        provider = resolve(cfg)["llm"]["provider"]
        cfg = config_mod.apply_overrides(cfg, services=[f"{provider}.model={args.model}"])
    if args.offset is not None:
        cfg["offset"] = args.offset
    if args.report:
        cfg.setdefault("report", {})["level"] = args.report
    config_mod.report_level(cfg)         # validate early
    resolve(cfg)                         # validate services early
    return cfg


def _offset(cfg, pdf: Path) -> int:
    value = cfg.get("offset", 0)
    if str(value) != "auto":
        try:
            return int(value)
        except ValueError:
            raise ConfigError(f"offset must be a number or 'auto', got {value!r}") from None
    from pypdf import PdfReader
    from .pdf.offset import estimate_offset
    est = estimate_offset(PdfReader(str(pdf)))
    if not est:
        raise ConfigError("automatic offset found no page numbers; give the offset by hand")
    print(f"Automatic offset: {est['offset']} ({est['votes']} of {est['samples']} pages with a number)")
    for pg, c in est["divergent"][:5]:
        print(f"Warning: on PDF page {pg} the numbers point to offset {c}; check with 'profile'.")
    return est["offset"]


def cmd_steps() -> int:
    from .pipeline import Pipeline  # noqa: F401  (registers everything)
    order = [s["name"] for s in config_mod.load("default")["steps"]]
    rank = {name: k for k, name in enumerate(order)}
    print("Steps in the run order of the default config (configs/default.json).")
    for phase in PHASES:
        steps = sorted((c for c in REGISTRY.values() if c.phase == phase),
                       key=lambda c: rank.get(c.name, len(rank)))
        if not steps:
            continue
        print(f"== {phase}")
        for cls in steps:
            extra = "" if cls.name in rank else "  [not in the default config]"
            engines = f"  [engine: {', '.join(sorted(cls.engines))}]" if cls.engines else ""
            print(f"  {cls.name}: {cls.description}{engines}{extra}")
            for key, value in cls.params.items():
                print(f"      {key} = {json.dumps(value, ensure_ascii=False)}")
    from .engines.base import ENGINES
    print("== engines")
    for cls in ENGINES.values():
        print(f"  {cls.name}: {cls.description}")
        for key, value in cls.params.items():
            print(f"      {key} = {json.dumps(value, ensure_ascii=False)}")
    from .services import DEFAULTS
    print("== services")
    for section, values in DEFAULTS.items():
        for key, value in values.items():
            print(f"      {section}.{key} = {json.dumps(value, ensure_ascii=False)}")
    return 0


def _run(cfg, ctx, out_md: Path) -> int:
    from .pipeline import Pipeline
    pipe = Pipeline(cfg)
    for name, why in pipe.skipped:
        print(f"Skipped: {name} ({why})")
    ctx.output_md = out_md
    t0 = time.perf_counter()
    doc = pipe.run(ctx)
    out_md.write_text(doc.text, encoding="utf-8")
    txt, _ = ctx.report.write(out_md, config_mod.report_level(cfg))
    print(f"Done in {time.perf_counter() - t0:.1f} s. Markdown saved to: {out_md}")
    print(f"Report: {txt} ({len(ctx.report.entries)} changes, "
          f"{ctx.report.review_count} to review)")
    return 0


def _parse_pages(text):
    if not text:
        return None
    a, _, b = text.partition("-")
    return (int(a), int(b or a))


def _step_param(cfg, step, key, default=None):
    from .pipeline import Pipeline  # noqa: F401  (registers the steps)
    for item in cfg.get("steps", []):
        if item.get("name") == step:
            return item.get("params", {}).get(key, REGISTRY[step].params.get(key, default))
    return default


def cmd_images(args) -> int:
    from .images import command
    from .images.catalog import triage_params_of
    from .pipeline import Pipeline  # noqa: F401  (registers the steps)
    pdf = args.pdf.resolve()
    if not pdf.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf}")
    if args.images_command == "review":
        cfg = _load_config(args)
        pages = _parse_pages(args.pages)
        out_dir = (args.output_dir or pdf.parent).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        params = {k: _step_param(cfg, "collect_images", k) for k in REGISTRY["collect_images"].params}
        from types import SimpleNamespace
        return command.review(pdf, command.output_md_for(pdf, out_dir, pages), pages, _offset(cfg, pdf),
                              args.only_doubt, args.all, triage_params_of(SimpleNamespace(**params)))
    md = args.markdown.resolve()
    return command.extract(pdf, md, only=args.only, fmt=args.image_format, quality=args.webp_quality,
                           dry_run=args.dry_run)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "steps":
            return cmd_steps()
        if args.command == "images":
            return cmd_images(args)
        if args.command == "profile":
            from .profile import profile
            pdf = args.pdf.resolve()
            if not pdf.is_file():
                raise FileNotFoundError(f"PDF not found: {pdf}")
            text = profile(pdf)
            print(text)
            if args.save is not None:
                folder = Path(args.save) if args.save else pdf.parent
                target = folder / f"{pdf.stem}.profile.txt"
                target.write_text(text + "\n", encoding="utf-8")
                print(f"\nProfile saved to: {target}")
            return 0
        if args.command == "translate":
            md = args.markdown.resolve()
            if not md.is_file():
                raise FileNotFoundError(f"Markdown not found: {md}")
            cfg = _load_config(args, engine="markdown", engine_params={"path": str(md)})
            steps = {s["name"]: s for s in cfg["steps"]}

            def put(step, key, value):
                if step not in steps:
                    raise ConfigError(f"the config has no step {step}")
                steps[step].setdefault("params", {})[key] = value
            if args.glossary:
                put("glossary_lookup", "path", str(args.glossary))
            if args.pages:
                put("split_segments", "pages", args.pages)
            if args.include_proposed:
                put("glossary_lookup", "include_proposed", True)
            if args.no_cache:
                put("translate_model", "cache_dir", "")
            if args.side_by_side:
                put("assemble_translation", "side_by_side", True)
            ctx = Context(pdf_path=None, config=cfg)
            ctx.data["source_name"] = md.name
            suffix = f".p{args.pages}" if args.pages else ""
            out = args.output or md.with_name(f"{md.stem}{suffix}.pt.md")
            return _run(cfg, ctx, out.resolve())
        if args.command == "glossary":
            from .glossary.extract import run as run_glossary
            from .services import resolve
            cfg = config_mod.apply_overrides(config_mod.load(args.config), services=args.service)
            if not args.pairs.is_file():
                raise FileNotFoundError(f"pairs file not found: {args.pairs}")
            return run_glossary(args.pairs, args.output, resolve(cfg)["glossary"])
        if args.command == "config":
            print(json.dumps(_load_config(args), ensure_ascii=False, indent=2))
            return 0
        if args.command == "post":
            cfg = _load_config(args, engine="markdown", engine_params={"path": str(args.markdown)})
            pdf = args.pdf.resolve()
            ctx = Context(pdf_path=pdf, config=cfg, offset=_offset(cfg, pdf))
            out = args.output or args.markdown.with_name(args.markdown.stem + ".post.md")
            return _run(cfg, ctx, out.resolve())
        if args.command == "convert":
            cfg = _load_config(args)
            pdf = args.pdf.resolve()
            if not pdf.is_file():
                raise FileNotFoundError(f"PDF not found: {pdf}")
            pages = _parse_pages(args.pages)
            out_dir = (args.output_dir or pdf.parent).resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            review_mode = _step_param(cfg, "collect_images", "review", "auto")
            if review_mode in ("manual", "doubt") and cfg["engine"].get("name") == "docling":
                from .images import command
                from .images.catalog import paths_for
                out_md = command.output_md_for(pdf, out_dir, pages)
                if not paths_for(out_md)["review"].exists():
                    from types import SimpleNamespace
                    from .images.catalog import triage_params_of
                    from .pipeline import Pipeline  # noqa: F401
                    params = {k: _step_param(cfg, "collect_images", k)
                              for k in REGISTRY["collect_images"].params}
                    code = command.review(pdf, out_md, pages, _offset(cfg, pdf), review_mode == "doubt",
                                          False, triage_params_of(SimpleNamespace(**params)))
                    print("Conversion stopped: review the images, then run the same command again.")
                    return code
            ctx = Context(pdf_path=pdf, config=cfg, offset=_offset(cfg, pdf), output_dir=out_dir,
                          pages=pages)
            mode = ctx.services["images"]["mode"]
            if mode != "ocr" and cfg["engine"].get("name") == "docling":
                from .llm import provider_for
                providers = {provider_for(ctx.services, role): role for role in ("images", "text")}
                for role in providers.values():
                    ctx.llm(role).check()
                print(f"Image reading: {mode} ({provider_for(ctx.services, 'images')})")
            else:
                print(f"Image reading: {mode}")
            suffix = f".p{pages[0]}-{pages[1]}" if pages else ""
            return _run(cfg, ctx, out_dir / f"{pdf.stem}{suffix}.md")
    except Exception as e:
        from .glossary.table import GlossaryError
        if isinstance(e, (ConfigError, FileNotFoundError, NotImplementedError, LLMError, ImportError,
                          GlossaryError)):
            print(f"Error: {e}", file=sys.stderr)
            return 2
        raise
    return 1
