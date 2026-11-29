"""Command line.

    python -m pdf2md convert BOOK.pdf [-o DIR] [--pages A-B] [options]
    python -m pdf2md post BOOK.md --pdf BOOK.pdf [-o OUT.md] [options]
    python -m pdf2md profile BOOK.pdf [--save]
    python -m pdf2md steps                  # steps, parameters and defaults
    python -m pdf2md config [options]       # final config, as JSON

Options shared by convert/post/config:
    --config FILE|NAME       config JSON (default: configs/default.json)
    --offset N|auto          PDF page - printed page (default: config "offset", else 0)
    --set STEP.PARAM=VALUE   step parameter (VALUE parsed as JSON)
    --enable STEP / --disable STEP
    --engine-set PARAM=VALUE engine parameter
    --service SECTION.KEY=VALUE   e.g. ollama.model=gemma:gen, images.mode=ocr
    --images auto|ocr|model  shortcut for --service images.mode=...
    --model NAME             shortcut for --service ollama.model=...
    --report review|all      report verbosity (default: config "report.level", else review)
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
    p.add_argument("--model")
    p.add_argument("--report", choices=("review", "all"),
                   help="relatório: só os itens [REVISAR] (padrão) ou todas as alterações")


def build_parser():
    parser = argparse.ArgumentParser(prog="pdf2md", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("convert", help="converte um PDF")
    c.add_argument("pdf", type=Path)
    c.add_argument("-o", "--output-dir", type=Path)
    c.add_argument("--pages", help="intervalo de páginas do PDF, ex. 20-45")
    _common(c)
    p = sub.add_parser("post", help="só pós-processa um Markdown já convertido")
    p.add_argument("markdown", type=Path)
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("-o", "--output", type=Path)
    _common(p)
    f = sub.add_parser("profile", help="levantamento rápido do PDF (só pypdf)")
    f.add_argument("pdf", type=Path)
    f.add_argument("--save", nargs="?", const="", metavar="DIR",
                   help="grava <nome>.perfil.txt (ao lado do PDF ou em DIR)")
    g = sub.add_parser("glossary", help="glossário EN->PT a partir de pares de livros convertidos")
    g.add_argument("pairs", type=Path, help="JSON com os pares de livros (PDF2MD.md §5.26)")
    g.add_argument("-o", "--output", type=Path, default=Path("glossary/glossario.tsv"))
    g.add_argument("--config", default="default")
    g.add_argument("--service", action="append", default=[], metavar="glossary.KEY=VALUE")
    t = sub.add_parser("translate", help="traduz um Markdown já convertido (EN->PT) com o glossário")
    t.add_argument("markdown", type=Path)
    t.add_argument("-o", "--output", type=Path, help="padrão: <nome>.pt.md ao lado do original")
    t.add_argument("--glossary", type=Path, help="padrão: glossary/glossario.tsv")
    t.add_argument("--pages", help="só as páginas impressas A-B, ex. 10-20")
    t.add_argument("--include-proposed", action="store_true",
                   help="usa também os termos 'proposed' do glossário")
    t.add_argument("--no-cache", action="store_true")
    t.add_argument("--side-by-side", action="store_true", help="grava também <nome>.lado-a-lado.md")
    _common(t, config="translate")
    sub.add_parser("steps", help="lista os passos e seus parâmetros")
    k = sub.add_parser("config", help="mostra a config final (com extends e overrides)")
    _common(k)
    return parser


def _parse_pairs(items, what):
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep:
            raise ConfigError(f"{what} espera CHAVE=VALOR, recebeu {item!r}")
        try:
            out[key] = json.loads(value)
        except json.JSONDecodeError:
            out[key] = value
    return out


def _load_config(args, engine=None, engine_params=None):
    cfg = config_mod.load(args.config)
    services = list(args.service)
    if args.images:
        services.append(f"images.mode={args.images}")
    if args.model:
        services.append(f"ollama.model={args.model}")
    params = {**_parse_pairs(args.engine_set, "--engine-set"), **(engine_params or {})}
    cfg = config_mod.apply_overrides(cfg, sets=args.set, enable=args.enable, disable=args.disable,
                                     engine=engine, engine_params=params, services=services)
    if args.offset is not None:
        cfg["offset"] = args.offset
    if args.report:
        cfg.setdefault("report", {})["level"] = args.report
    config_mod.report_level(cfg)         # validate early
    from .services import resolve
    resolve(cfg)                         # validate services early
    return cfg


def _offset(cfg, pdf: Path) -> int:
    value = cfg.get("offset", 0)
    if str(value) != "auto":
        try:
            return int(value)
        except ValueError:
            raise ConfigError(f"offset deve ser um número ou 'auto', recebeu {value!r}") from None
    from pypdf import PdfReader
    from .pdf.offset import estimate_offset
    est = estimate_offset(PdfReader(str(pdf)))
    if not est:
        raise ConfigError("offset automático não encontrou números de página; informe o offset à mão")
    print(f"Offset automático: {est['offset']} ({est['votes']} de {est['samples']} páginas com número)")
    for pg, c in est["divergent"][:5]:
        print(f"Aviso: na página {pg} do PDF os números indicam offset {c}; confira com 'profile'.")
    return est["offset"]


def cmd_steps() -> int:
    from .pipeline import Pipeline  # noqa: F401  (registers everything)
    order = [s["name"] for s in config_mod.load("default")["steps"]]
    rank = {name: k for k, name in enumerate(order)}
    print("Passos na ordem de execução da config padrão (configs/default.json).")
    for phase in PHASES:
        steps = sorted((c for c in REGISTRY.values() if c.phase == phase),
                       key=lambda c: rank.get(c.name, len(rank)))
        if not steps:
            continue
        print(f"== {phase}")
        for cls in steps:
            extra = "" if cls.name in rank else "  [fora da config padrão]"
            engines = f"  [motor: {', '.join(sorted(cls.engines))}]" if cls.engines else ""
            print(f"  {cls.name}: {cls.description}{engines}{extra}")
            for key, value in cls.params.items():
                print(f"      {key} = {json.dumps(value, ensure_ascii=False)}")
    from .engines.base import ENGINES
    print("== motores (engine)")
    for cls in ENGINES.values():
        print(f"  {cls.name}: {cls.description}")
        for key, value in cls.params.items():
            print(f"      {key} = {json.dumps(value, ensure_ascii=False)}")
    from .services import DEFAULTS
    print("== serviços (services)")
    for section, values in DEFAULTS.items():
        for key, value in values.items():
            print(f"      {section}.{key} = {json.dumps(value, ensure_ascii=False)}")
    return 0


def _run(cfg, ctx, out_md: Path) -> int:
    from .pipeline import Pipeline
    pipe = Pipeline(cfg)
    for name, why in pipe.skipped:
        print(f"Pulado: {name} ({why})")
    ctx.output_md = out_md
    t0 = time.perf_counter()
    doc = pipe.run(ctx)
    out_md.write_text(doc.text, encoding="utf-8")
    txt, _ = ctx.report.write(out_md, config_mod.report_level(cfg))
    print(f"Concluído em {time.perf_counter() - t0:.1f} s. Markdown salvo em: {out_md}")
    print(f"Relatório: {txt} ({len(ctx.report.entries)} alterações, "
          f"{ctx.report.review_count} para revisar)")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.command == "steps":
            return cmd_steps()
        if args.command == "profile":
            from .profile import profile
            pdf = args.pdf.resolve()
            if not pdf.is_file():
                raise FileNotFoundError(f"PDF não encontrado: {pdf}")
            text = profile(pdf)
            print(text)
            if args.save is not None:
                folder = Path(args.save) if args.save else pdf.parent
                target = folder / f"{pdf.stem}.perfil.txt"
                target.write_text(text + "\n", encoding="utf-8")
                print(f"\nPerfil salvo em: {target}")
            return 0
        if args.command == "translate":
            md = args.markdown.resolve()
            if not md.is_file():
                raise FileNotFoundError(f"Markdown não encontrado: {md}")
            cfg = _load_config(args, engine="markdown", engine_params={"path": str(md)})
            steps = {s["name"]: s for s in cfg["steps"]}

            def put(step, key, value):
                if step not in steps:
                    raise ConfigError(f"a config não tem o passo {step}")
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
                raise FileNotFoundError(f"arquivo de pares não encontrado: {args.pairs}")
            return run_glossary(args.pairs, args.output, resolve(cfg)["glossary"])
        if args.command == "config":
            print(json.dumps(_load_config(args), ensure_ascii=False, indent=2))
            return 0
        if args.command == "post":
            cfg = _load_config(args, engine="markdown", engine_params={"path": str(args.markdown)})
            pdf = args.pdf.resolve()
            ctx = Context(pdf_path=pdf, config=cfg, offset=_offset(cfg, pdf))
            out = args.output or args.markdown.with_name(args.markdown.stem + ".pos.md")
            return _run(cfg, ctx, out.resolve())
        if args.command == "convert":
            cfg = _load_config(args)
            pdf = args.pdf.resolve()
            if not pdf.is_file():
                raise FileNotFoundError(f"PDF não encontrado: {pdf}")
            pages = None
            if args.pages:
                a, _, b = args.pages.partition("-")
                pages = (int(a), int(b or a))
            out_dir = (args.output_dir or pdf.parent).resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            ctx = Context(pdf_path=pdf, config=cfg, offset=_offset(cfg, pdf), output_dir=out_dir,
                          pages=pages)
            mode = ctx.services["images"]["mode"]
            if mode != "ocr" and cfg["engine"].get("name") == "docling":
                ctx.ollama.check_model()
            print(f"Leitura das imagens: {mode}")
            suffix = f".p{pages[0]}-{pages[1]}" if pages else ""
            return _run(cfg, ctx, out_dir / f"{pdf.stem}{suffix}.md")
    except Exception as e:
        from .glossary.table import GlossaryError
        from .vision.ollama import OllamaError
        if isinstance(e, (ConfigError, FileNotFoundError, NotImplementedError, OllamaError, ImportError,
                          GlossaryError)):
            print(f"Erro: {e}", file=sys.stderr)
            return 2
        raise
    return 1
