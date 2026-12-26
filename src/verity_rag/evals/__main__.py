"""`python -m verity_rag.evals`: golden-set tools (`make check-golden`, `make golden-template`,
`make page`, `make find`), none of which writes a label, the eval runner and report
(`make eval`, `make report`), and the CI eval gate (`make smoke`).
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import (
    DEFAULT_CONFIG_PATH,
    LLMConfig,
    Settings,
    experiment_path,
    load_settings,
)
from verity_rag.evals.calibration import (
    SheetItem,
    agreements,
    half,
    judge_sheet,
    render_calibration,
    sheet_items,
)
from verity_rag.evals.golden import (
    GoldenRecord,
    check,
    labelled,
    load_golden,
    load_seeds,
    summary,
    template,
    write_jsonl,
)
from verity_rag.evals.judge import CompletionClient, Judgement
from verity_rag.evals.labeling import (
    Candidate,
    ParsedCorpus,
    dense_candidates,
    keyword_candidates,
)
from verity_rag.evals.modes import mode_sample, render_modes, with_router
from verity_rag.llm import Completion

EXCERPT_CHARS = 160

logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    root = Path.cwd()
    experiment = getattr(args, "experiment", None)
    settings = load_settings(
        root / DEFAULT_CONFIG_PATH, experiment_path(experiment, root) if experiment else None
    )
    command: int = args.run(args, settings, root)
    return command


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Golden-set tools and the eval runner.")
    commands = parser.add_subparsers(required=True)

    check_cmd = commands.add_parser("check", help="check a golden file against §12.1")
    check_cmd.add_argument("path", nargs="?", help="default: evals.golden.path in the config")
    check_cmd.add_argument("--no-quotes", action="store_true", help="skip the quote check")
    check_cmd.set_defaults(run=_check)

    template_cmd = commands.add_parser("template", help="write a blank golden file")
    template_cmd.add_argument("out", help="where to write it, e.g. .scratch/golden_v0.jsonl")
    template_cmd.set_defaults(run=_template)

    page_cmd = commands.add_parser("page", help="print one PDF page's parsed text")
    page_cmd.add_argument("document", help="a source ID from corpus/sources.yaml")
    page_cmd.add_argument("page", type=int, help="PDF page number, from 1")
    page_cmd.add_argument(
        "--clean", action="store_true", help="after the layout cleanup: margin notes reattached"
    )
    page_cmd.set_defaults(run=_page)

    search_cmd = commands.add_parser("search", help="find a phrase in the parsed pages")
    search_cmd.add_argument("phrase")
    search_cmd.set_defaults(run=_search)

    find_cmd = commands.add_parser("find", help="list pages that may answer a question")
    find_cmd.add_argument("question")
    find_cmd.add_argument("--limit", type=int, default=10)
    find_cmd.set_defaults(run=_find)

    eval_cmd = commands.add_parser("run", help="evaluate a split; resumes a stopped run")
    eval_cmd.add_argument(
        "--split",
        choices=["dev", "test", "smoke", "modes"],
        default="dev",
        help="smoke: retrieval on all of dev, answers on the smoke sample (the CI gate); "
        "modes: the sample for fixed against agentic retrieval (E9)",
    )
    eval_cmd.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="2, 3, ...: the same run again, with an LLM cache of its own",
    )
    eval_cmd.add_argument("--experiment", "-e", help="e.g. E0: merge configs/experiments/E0.yaml")
    eval_cmd.add_argument("--golden", help="default: evals.golden.path in the config")
    eval_cmd.add_argument(
        "--retrieval-only", action="store_true", help="no answers: retrieval metrics only"
    )
    eval_cmd.set_defaults(run=_eval)

    report_cmd = commands.add_parser("report", help="write the Markdown report of a run")
    report_cmd.add_argument("run_dir", nargs="?", help="default: the latest run")
    report_cmd.set_defaults(run=_report)

    modes_cmd = commands.add_parser(
        "modes", help="compare fixed and agentic retrieval over their repeated runs (E9)"
    )
    modes_cmd.add_argument("run_dirs", nargs="+", help="every run, e.g. evals/out/E9-modes-*")
    modes_cmd.set_defaults(run=_modes)

    ablations_cmd = commands.add_parser("ablations", help="write the ablation table")
    ablations_cmd.set_defaults(run=_ablations)

    gate_cmd = commands.add_parser("gate", help="check a smoke run against the thresholds")
    gate_cmd.add_argument("run_dir", nargs="?", help="default: the latest smoke run")
    gate_cmd.add_argument(
        "--baseline", help="default: regression.baseline in the thresholds file (CI: base branch)"
    )
    gate_cmd.set_defaults(run=_gate)

    sheet_cmd = commands.add_parser(
        "calibration-sheet", help="add a run's answers, unlabelled, to the calibration sheet"
    )
    sheet_cmd.add_argument("run_dirs", nargs="+", help="eval runs, e.g. evals/out/E0-dev-...")
    sheet_cmd.set_defaults(run=_calibration_sheet)

    calibrate_cmd = commands.add_parser(
        "calibrate", help="judge the labelled answers and report Cohen's kappa"
    )
    calibrate_cmd.add_argument(
        "--half", choices=["draft", "measure"], help="only one half of the sheet (default: all)"
    )
    calibrate_cmd.set_defaults(run=_calibrate)

    sweep_cmd = commands.add_parser("sweep", help="replay gate 1 thresholds on a run (E8)")
    sweep_cmd.add_argument("run_dir", nargs="?", help="default: the latest dev run")
    sweep_cmd.set_defaults(run=_sweep)
    injection_cmd = commands.add_parser("injection", help="run the prompt-injection test set")
    injection_cmd.set_defaults(run=_injection)
    return parser


def _check(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    config = settings.evals.golden
    path = Path(args.path) if args.path else root / config.path
    if not path.is_file():
        sys.stderr.write(f"No golden file at {path}\n")
        return 2
    records, problems = load_golden(path)
    corpus = ParsedCorpus(root / settings.ingest.data_dir)
    page_text = None if args.no_quotes else corpus.page_text
    problems += check(records, config, page_text)
    lines = [f"{path}: {len(records)} questions, {labelled(records)} fully labelled"]
    for field, counts in summary(records).items():
        lines.append(f"  {field}: " + ", ".join(f"{key} {value}" for key, value in counts.items()))
    lines.append(f"{len(problems)} problems" + (":" if problems else ""))
    lines.extend(f"  {problem}" for problem in problems)
    sys.stdout.write("\n".join(lines) + "\n")
    return 1 if problems else 0


def _template(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    config = settings.evals.golden
    out = Path(args.out)
    if out.exists():
        sys.stderr.write(f"{out} exists; not overwriting it\n")
        return 2
    records = template(load_seeds(root / config.seed_questions), config)
    write_jsonl(records, out)
    test = sum(1 for record in records if record.split == "test")
    sys.stdout.write(f"Wrote {len(records)} blank questions to {out} ({test} test)\n")
    return 0


def _page(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    corpus = ParsedCorpus(root / settings.ingest.data_dir)
    page = corpus.page(args.document, args.page, clean=args.clean)
    if page is None:
        sys.stderr.write(f"No parsed page {args.document} p. {args.page}\n")
        return 2
    image = f"Image: {page.image}\n" if page.image else ""
    sys.stdout.write(f"{page.document} p. {page.page}\n{image}\n{page.text}\n")
    return 0


def _search(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    hits = ParsedCorpus(root / settings.ingest.data_dir).search(args.phrase)
    lines = [f"{document} p. {page}: ...{excerpt}..." for document, page, excerpt in hits]
    lines.append(f"{len(hits)} pages")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _find(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.db.session import connect
    from verity_rag.ingest.embed import SentenceTransformerEmbedder

    embedder = SentenceTransformerEmbedder(settings.embedding)
    with connect() as connection:
        version = settings.chunking.index_version
        keyword = keyword_candidates(connection, args.question, args.limit, version)
        dense = dense_candidates(connection, embedder, args.question, args.limit, version)
    sys.stdout.write(_format_candidates(keyword, dense))
    return 0


def _eval(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.db.session import connect
    from verity_rag.evals.run import build_meta, git_state, run_eval
    from verity_rag.ingest.embed import SentenceTransformerEmbedder
    from verity_rag.llm import LLMClient
    from verity_rag.retrieval.find import Finder
    from verity_rag.retrieval.rerank import CrossEncoderReranker
    from verity_rag.retrieval.rewrite import Rewriter

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    path = Path(args.golden) if args.golden else root / settings.evals.golden.path
    if not path.is_file():
        sys.stderr.write(f"No golden file at {path}: label and commit it first (#12)\n")
        return 2
    records, problems = load_golden(path)
    problems += check(records, settings.evals.golden)
    if problems:
        sys.stderr.write(f"{path} has {len(problems)} problems: run make check-golden\n")
        return 1
    split = [
        record for record in records if record.split == ("test" if args.split == "test" else "dev")
    ]
    if args.split == "modes":
        split = mode_sample(split, settings.evals.modes)
    smoke_ids = _smoke_ids(split, settings, root) if args.split == "smoke" else None
    meta = build_meta(
        settings,
        root,
        args.experiment,
        args.split,
        path,
        split,
        git_state(root),
        smoke_ids or (),
        args.retrieval_only,
        args.repeat,
    )
    generate_ids = set() if args.retrieval_only else smoke_ids
    embedder = SentenceTransformerEmbedder(settings.embedding)
    reranker = CrossEncoderReranker(settings.rerank) if settings.rerank.enabled else None
    llm = LLMClient(_repeat_llm(settings.llm, args.repeat))
    # The rewrite and the agent are part of retrieval: they call a model even in a
    # retrieval-only run.
    rewriter = Rewriter(llm, settings.rewrite, root) if settings.rewrite.enabled else None

    def count_tokens(text: str) -> int:
        return len(embedder.encode(text))

    client: CompletionClient = NoLLM() if args.retrieval_only else llm
    with connect() as connection:
        finder = Finder(connection, embedder, settings, count_tokens, reranker, rewriter, llm, root)
        run_dir = run_eval(
            split, settings, root, meta, finder.find, client, generate_ids, count_tokens
        )
    sys.stdout.write(f"Run finished: {run_dir}\nThen: make report\n")
    return 0


class NoLLM:
    """The client of a retrieval-only run, which must make no LLM calls."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        raise RuntimeError(f"a retrieval-only run made an LLM call ({role})")


def _smoke_ids(records: Sequence[GoldenRecord], settings: Settings, root: Path) -> set[str]:
    from verity_rag.evals.gate import load_thresholds, smoke_sample

    smoke = load_thresholds(root / settings.evals.gate.thresholds).smoke
    return {record.id for record in smoke_sample(records, smoke)}


def _report(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.ablations import summarize
    from verity_rag.evals.report import render, report_name
    from verity_rag.evals.run import load_meta, load_results

    run_config = settings.evals.run
    run_dir = Path(args.run_dir) if args.run_dir else _latest_run(root / run_config.out_dir)
    if run_dir is None:
        sys.stderr.write("No runs yet: make eval SPLIT=dev\n")
        return 2
    meta, results = load_meta(run_dir), load_results(run_dir)
    if meta.description is None and meta.experiment:  # a run from before descriptions
        experiment = load_settings(
            root / DEFAULT_CONFIG_PATH, experiment_path(meta.experiment, root)
        )
        meta = meta.model_copy(update={"description": experiment.description})
    out = root / run_config.reports_dir / report_name(meta)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(meta, results, run_config), encoding="utf-8")
    summary = summarize(meta, results, run_config, out.name)
    out.with_suffix(".json").write_text(summary.model_dump_json(indent=2) + "\n", "utf-8")
    sys.stdout.write(f"Wrote {out} and its JSON summary\nThen: make ablations\n")
    return 0


def _ablations(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.ablations import load_summaries, quality_chart, render_ablations

    run_config = settings.evals.run
    out = root / run_config.ablations
    summaries = load_summaries(root / run_config.reports_dir)
    chart = quality_chart(summaries)
    chart_name = None
    if chart is not None:
        chart_path = out.with_suffix(".svg")
        chart_path.write_text(chart, "utf-8")
        chart_name = chart_path.name
    out.write_text(render_ablations(summaries, chart_name), "utf-8")
    sys.stdout.write(f"Wrote {out}\n")
    return 0


def _gate(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.gate import (
        failed,
        gate_result,
        load_baseline,
        load_thresholds,
        render_comment,
        run_checks,
    )
    from verity_rag.evals.run import load_meta, load_results

    gate = settings.evals.gate
    run_dir = (
        Path(args.run_dir)
        if args.run_dir
        else _latest_run(root / settings.evals.run.out_dir, split="smoke")
    )
    if run_dir is None:
        sys.stderr.write("No smoke runs yet: make smoke\n")
        return 2
    meta, results = load_meta(run_dir), load_results(run_dir)
    if len(results) < meta.question_count:
        sys.stderr.write(f"{run_dir} is unfinished: {len(results)} of {meta.question_count}\n")
        return 2
    thresholds = load_thresholds(root / gate.thresholds)
    current = gate_result(meta, results, settings.evals.run)
    baseline = load_baseline(
        Path(args.baseline) if args.baseline else root / thresholds.regression.baseline
    )
    checks = run_checks(current, baseline, thresholds)
    comment = render_comment(current, baseline, checks)
    out = root / gate.out_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "smoke.json").write_text(current.model_dump_json(indent=2) + "\n", encoding="utf-8")
    (out / "smoke.md").write_text(comment, encoding="utf-8")
    sys.stdout.write(comment)
    return 1 if failed(checks) else 0


def _calibration_sheet(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.db.session import connect
    from verity_rag.evals.labeling import chunks_by_id
    from verity_rag.evals.run import load_meta, load_results

    path = root / settings.evals.calibration.sheet
    items = _load_sheet(path)
    seen = {(item.run_id, item.question_id) for item in items}
    added: list[SheetItem] = []
    with connect() as connection:
        for run_dir in map(Path, args.run_dirs):
            meta = load_meta(run_dir)
            records, _ = load_golden(root / meta.dataset_path)
            questions = {r.id: (r.question or "", r.gold_answer or "") for r in records}
            new = sheet_items(
                meta,
                [r for r in load_results(run_dir) if (meta.run_id, r.id) not in seen],
                questions,
                lambda ids: chunks_by_id(connection, ids),
                meta.generator_top_k,
                start=len(items) + len(added) + 1,
            )
            added += new
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as sheet:
        sheet.writelines(item.model_dump_json() + "\n" for item in added)
    sys.stdout.write(f"Added {len(added)} answers to {path}; label them blind to the judge.\n")
    return 0


def _calibrate(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.judge import judge_answer
    from verity_rag.llm import LLMClient

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config, run_config = settings.evals.calibration, settings.evals.run
    labelled = [
        item
        for item in _load_sheet(root / config.sheet)
        if item.labelled
        and (args.half is None or half(item.question_id, config.split_seed) == args.half)
    ]
    if not labelled:
        sys.stderr.write(f"No labelled answers in {config.sheet}: make calibration-sheet\n")
        return 2
    prompt = root / config.judge_prompt

    def judge(items: Sequence[SheetItem], run: int) -> list[Judgement]:
        client = LLMClient(_repeat_llm(settings.llm, run))
        return [
            judge_answer(
                client,
                run_config.judge_role,
                prompt,
                item.question,
                item.gold_answer,
                item.answer,
                [source.chunk() for source in item.sources],
            )
            for item in items
        ]

    judgements, repeats = judge_sheet(labelled, judge, config.borderline_runs)
    report = render_calibration(
        agreements(labelled, judgements),
        len(labelled),
        settings.llm.roles[run_config.judge_role].model,
        str(config.judge_prompt),
        config.target_kappa,
        args.half,
        repeats,
    )
    (root / config.report).write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


def _modes(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.run import load_meta, load_results
    from verity_rag.retrieval.route import asks_several_things

    runs = [(load_meta(path), load_results(path)) for path in map(Path, args.run_dirs)]
    unfinished = [meta.run_id for meta, results in runs if len(results) < meta.question_count]
    if unfinished:
        sys.stderr.write(f"Not finished yet: {', '.join(unfinished)}\n")
        return 2
    records, _ = load_golden(root / settings.evals.golden.path)
    picked = {r.id for r in records if asks_several_things(r.question or "")}
    path = root / settings.evals.modes.report
    report = render_modes(with_router(runs, picked), settings.evals.run)
    path.write_text(report, encoding="utf-8")
    sys.stdout.write(f"Wrote {path}\n")
    return 0


def _repeat_llm(config: LLMConfig, run: int) -> LLMConfig:
    """The LLM config for a repeated run: a cache of its own, so that the second run asks
    the model again instead of reading the first one's reply."""
    if run == 1:
        return config
    folder = config.cache.dir / f"run-{run}"
    return config.model_copy(update={"cache": config.cache.model_copy(update={"dir": folder})})


def _sweep(args: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.charts import scatter_svg
    from verity_rag.evals.report import report_name
    from verity_rag.evals.run import load_meta, load_results
    from verity_rag.evals.sweep import candidates, grid, render_sweep, score_range, sweep

    config, run_config = settings.evals.sweep, settings.evals.run
    run_dir = Path(args.run_dir) if args.run_dir else _latest_run(root / run_config.out_dir, "dev")
    if run_dir is None:
        sys.stderr.write("No dev runs yet: make eval E=E8\n")
        return 2
    meta = load_meta(run_dir)
    results = load_results(run_dir)
    try:
        points = sweep(
            results,
            grid(config.step, *score_range(results, meta.generator_top_k)),
            settings.abstention.min_passages,
            meta.generator_top_k,
        )
    except ValueError as error:
        sys.stderr.write(f"{error}\n")
        return 2
    best = candidates(points, config.max_false_refusal)[:1]
    chart = scatter_svg(
        [
            (p.recall, p.precision)
            for p in points
            if p.recall is not None and p.precision is not None
        ],
        title="Abstention: precision against recall, gate 1 on a grid",
        x_label="Abstention recall",
        y_label="Abstention precision",
        highlight=[(p.recall or 0.0, p.precision or 0.0) for p in best],
    )
    stem = report_name(meta).removesuffix(".md") + "-sweep"
    reports = root / run_config.reports_dir
    reports.mkdir(parents=True, exist_ok=True)
    (reports / f"{stem}.svg").write_text(chart, encoding="utf-8")
    gate_1_alone = not any(result.generated for result in results)
    report = render_sweep(
        points, meta.run_id, config.max_false_refusal, f"{stem}.svg", gate_1_alone
    )
    (reports / f"{stem}.md").write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


def _injection(_: argparse.Namespace, settings: Settings, root: Path) -> int:
    from verity_rag.evals.injection import format_results, load_cases, load_passages, run_case
    from verity_rag.llm import LLMClient

    config = settings.evals.injection
    served = load_settings(root / DEFAULT_CONFIG_PATH, root / settings.api.pipeline)
    # The passages are given, not reranked, so gate 1 has no scores to read.
    gate = served.abstention.model_copy(update={"enabled": False})
    served = served.model_copy(update={"abstention": gate})
    passages = load_passages(root / config.corpus, config.documents)
    client = LLMClient(served.llm)
    results = []
    for case in load_cases(root / config.cases):
        results.append(run_case(client, served, case, passages, lambda text: len(text) // 4, root))
        logger.info("%s: %s", case.id, "; ".join(results[-1].problems) or "resisted")
    sys.stdout.write(format_results(results))
    return 1 if any(result.problems for result in results) else 0


def _load_sheet(path: Path) -> list[SheetItem]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [SheetItem.model_validate_json(line) for line in lines if line.strip()]


def _latest_run(out_dir: Path, split: str | None = None) -> Path | None:
    """The most recently started run folder, of one split if given."""
    from verity_rag.evals.run import META_FILE, load_meta

    runs = sorted(out_dir.glob(f"*/{META_FILE}"), key=lambda path: path.stat().st_mtime)
    runs = [run for run in runs if split is None or load_meta(run.parent).split == split]
    return runs[-1].parent if runs else None


def _format_candidates(keyword: Sequence[Candidate], dense: Sequence[Candidate]) -> str:
    lines = []
    for title, candidates in (("Keyword matches", keyword), ("Nearest chunks", dense)):
        lines.append(f"{title}:")
        if not candidates:
            lines.append("  (none)")
        for candidate in candidates:
            pages = (
                f"p. {candidate.page_start}"
                if candidate.page_start == candidate.page_end
                else f"pp. {candidate.page_start}-{candidate.page_end}"
            )
            excerpt = " ".join(candidate.excerpt.split())[:EXCERPT_CHARS]
            lines.append(f"  {candidate.score:.3f}  {candidate.document} {pages}: {excerpt}")
        lines.append("")
    lines.append("Then: make page DOC=[document] PAGE=[page] to read a page and copy a quote.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
