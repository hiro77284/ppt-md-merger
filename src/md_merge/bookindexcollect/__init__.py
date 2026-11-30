"""bookindexcollect: 結合済み MD から巻末索引の印を集め、索引データ YAML を書く。

印（``[語]{.index}`` / ``{{idx:語:よみ}}``）を語ごとにまとめ、出現した #id ブロック
（chapter / section / subsection）・ソースファイル・回数を ``kind: bookindex`` の
YAML（``output.bookindexfilename``）に書き出す。印が 1 つも無いときは書き出さない。
pandoc 段はこの YAML を読んで ``{{printindex}}`` を索引ページに展開する。
設計は docs/design_book_index.md。
"""

import argparse
import logging
from pathlib import Path

from md_merge._bookindex import BookIndexError, bookindex_settings, collect, load_terms, write_bookindex
from md_merge._output import EXIT_BAD_INPUT, EXIT_FAILURE, EXIT_NOT_FOUND, EXIT_OK, emit, setup_logging
from md_merge.merge._recipe import (
    apply_recipe_force,
    load_yaml,
    resolve_input_path,
    resolve_out_file,
    resolve_workdir,
    setup_recipe_file_logging,
)


def resolve_bookindex_path(recipe: dict, yaml_path: Path, workdir: Path | None) -> Path | None:
    """索引データ YAML のパス。output.bookindexfilename → targetbasefilename 由来 →
    mdfilename と同じ場所の ``<stem>_bookindex.yaml`` の順に決める。"""
    p = resolve_out_file(recipe, "bookindexfilename", yaml_path, workdir)
    if p is not None:
        return p
    merged = resolve_out_file(recipe, "mdfilename", yaml_path, workdir)
    if merged is None:
        return None
    return merged.with_name(f"{merged.stem}_bookindex.yaml")


def run(args: argparse.Namespace) -> int:
    setup_logging(args.log_level)

    yaml_path = resolve_input_path(args)
    if yaml_path is None:
        logging.error("No input file specified")
        return EXIT_BAD_INPUT
    if not yaml_path.exists():
        logging.error("Input file not found: %s", yaml_path)
        return EXIT_NOT_FOUND

    recipe = load_yaml(yaml_path)
    cli_workdir = Path(args.workdir).resolve() if getattr(args, "workdir", None) else None
    workdir = resolve_workdir(recipe, yaml_path, cli_workdir)
    setup_recipe_file_logging(recipe, yaml_path, workdir)
    apply_recipe_force(args, recipe)
    yaml_dir = yaml_path.parent

    merged_path = resolve_out_file(recipe, "mdfilename", yaml_path, workdir)
    if merged_path is None:
        logging.error("output.mdfilename is not specified in %s", yaml_path)
        return EXIT_BAD_INPUT
    out_path = resolve_bookindex_path(recipe, yaml_path, workdir)
    settings = bookindex_settings(recipe)
    term_paths = [p if Path(p).is_absolute() else yaml_dir / p for p in map(Path, settings["terms"])]

    logging.debug("yaml      : %s", yaml_path)
    logging.debug("merged md : %s", merged_path)
    logging.debug("bookindex : %s", out_path)
    for p in term_paths:
        logging.debug("terms     : %s", p)

    if args.dry_run:
        emit(args, "ok", "bookindexcollect", yaml_path, out_path, dry_run=True)
        return EXIT_OK

    if not merged_path.exists():
        logging.error("Merged MD not found: %s", merged_path)
        return EXIT_NOT_FOUND

    content = merged_path.read_text(encoding="utf-8")
    try:
        result = collect(content, load_terms(term_paths), missing_yomi=settings["missing-yomi"])
    except BookIndexError as e:
        logging.error("%s", e)
        return EXIT_FAILURE

    terms = result["terms"]
    if not terms:
        if result["printindex"]:
            logging.warning("[bookindex] {{printindex}} がありますが、索引の印（[語]{.index} / {{idx:}}）が 1 つもありません")
        # 前回の実行で書いた索引データが残っていると pandoc 段が古い索引を出すので消す
        if out_path.exists():
            try:
                out_path.unlink()
                logging.info("[bookindex] 印が無いので古い索引データを削除しました: %s", out_path)
            except OSError as e:
                logging.warning("[bookindex] 古い索引データを削除できません: %s: %s", out_path, e)
        emit(args, "ok", "bookindexcollect", yaml_path, "(索引の印なし)")
        return EXIT_OK

    if out_path.exists() and not getattr(args, "force", False):
        logging.error("Book index file already exists (use --force to overwrite): %s", out_path)
        return EXIT_FAILURE

    if not result["printindex"]:
        logging.info("[bookindex] 索引の印はありますが {{printindex}} がありません（索引ページは出ません）")
    write_bookindex(out_path, terms, yaml_path, yaml_dir)
    logging.info("[bookindex] %d 語（印 %d 個）: %s", len(terms), result["mark_count"], out_path)
    emit(args, "ok", "bookindexcollect", yaml_path, out_path)
    return EXIT_OK
