import argparse
import sys
from importlib.metadata import version, PackageNotFoundError

from md_merge._output import EXIT_FAILURE
from md_merge._procedure import ProcedureNotationError
from md_merge.checkgen import run as run_checkgen
from md_merge.checkverify import run as run_checkverify
from md_merge.validate import run as run_validate
from md_merge.explain import run as run_explain
from md_merge.crop import run as run_crop
from md_merge.crop_to_pdf import run as run_crop_to_pdf
from md_merge.pptdeletecsl import run as run_pptdeletecsl
from md_merge.pptimgexport import run as run_pptimgexport
from md_merge.pptmdexport import run as run_pptmdexport
from md_merge.pptyamlexport import run as run_pptyamlexport
from md_merge.ppt_to_pdf import run as run_ppt_to_pdf
from md_merge.ppt_to_puremd import run as run_ppt_to_puremd
from md_merge.ppt_to_githubmd import run as run_ppt_to_githubmd
from md_merge.ppt_build import run as run_ppt_build
from md_merge.githubmd import run as run_githubmd
from md_merge.merge import run as run_merge
from md_merge.idcollect import run as run_idcollect
from md_merge.bookindexcollect import run as run_bookindexcollect
from md_merge.idresolve import run as run_idresolve
from md_merge.pandoc import run as run_pandoc
from md_merge.pptmerge import run as run_pptmerge
from md_merge.pptpdfexport import run as run_pptpdfexport
from md_merge.puremd import run as run_puremd
from md_merge.render import run as run_render
from md_merge.transfer import run as run_transfer
from md_merge.ppt_to_transfer import run as run_ppt_to_transfer
from md_merge.notecomexport import run as run_notecomexport
from md_merge.ppt_to_notecom import run as run_ppt_to_notecom


def _make_common_parser() -> argparse.ArgumentParser:
    """Parent parser carrying options shared across all subcommands."""
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument(
        "--log-level", "-l",
        choices=["debug", "info", "warn", "error"],
        default="info",
        metavar="LEVEL",
        dest="log_level",
        help="Log level (debug|info|warn|error)",
    )
    p.add_argument("--dry-run", action="store_true", help="Show actions without writing files")
    p.add_argument("--json", action="store_true", help="Output results as JSON to stdout")
    p.add_argument("--constants", metavar="FILE", action="append", default=None,
                   help="TOML constants file for __NAME__ substitution (repeatable)")
    p.add_argument(
        "--var", metavar="NAME=VALUE", action="append", default=None, dest="cli_vars",
        help="Override recipe vars: (NAME=VALUE, or NAME alone = true). Used by {{v:NAME}} and "
             "{{#if:NAME}} condition blocks / procedure when: var. Repeatable",
    )
    p.add_argument(
        "--keep-work", action="store_true", dest="keep_work",
        help="Retain work_ intermediate files after completion (only effective for ppt_build / ppt_to_pdf / ppt_to_transfer / ppt_to_puremd / ppt_to_githubmd / ppt_to_notecom; ignored with a warning elsewhere). "
             "Does not keep --preprocess copies (use --keep-preprocessed)",
    )
    p.add_argument(
        "--keep-preprocessed", action="store_true", dest="keep_preprocessed",
        help="Keep the --preprocess copies (<stem>_preprocessed.pptx in output.preprocessdir, else outputdir) "
             "after the run; by default they are deleted at the end even with --keep-work, on failure too "
             "(effective for pptmerge / ppt_build / ppt_to_*; ignored with a warning elsewhere)",
    )
    p.add_argument(
        "--yes-clear-dir", action="store_true", dest="yes_clear_dir",
        help="Approve clear-dir-before-merge without the confirmation prompt (empties the merge image-dir). "
             "Separate from --force, which only overwrites output files. Only effective for subcommands that "
             "run merge; ignored with a warning elsewhere",
    )
    return p


def _get_version() -> str:
    try:
        return version("pptmdmerge")
    except PackageNotFoundError:
        return "unknown"


def _make_parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="pptmdmerge",
        description="Merge multiple Markdown files from a YAML recipe.",
    )
    root.add_argument("--version", action="version", version=f"%(prog)s {_get_version()}")
    common = _make_common_parser()
    sub = root.add_subparsers(dest="subcommand", required=True)

    # ── merge ──────────────────────────────────────────────────────────────
    merge = sub.add_parser(
        "merge",
        parents=[common],
        help="Merge md files according to a YAML recipe",
    )
    merge.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    merge.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    merge.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    merge.add_argument("--no-copy-images", action="store_true", dest="no_copy_images", help="Skip image copying")
    merge.add_argument("--image-dir", metavar="NAME", dest="image_dir", help="Image output directory name")
    merge.add_argument(
        "--flatten-images",
        action="store_true",
        dest="flatten_images",
        help="Copy all images into a single flat directory under the output path",
    )
    merge.add_argument(
        "--image-naming",
        metavar="MODE",
        dest="image_naming",
        choices=("preserve", "sanitize"),
        help="Copied image basename: preserve (default, keep as-is) or sanitize (ASCII slug)",
    )
    merge.add_argument(
        "--image-collision",
        metavar="MODE",
        dest="image_collision",
        choices=("rename", "overwrite"),
        help="When two different source images map to the same copy destination: "
             "rename (default, add _1/_2) or overwrite (warn and clobber)",
    )
    merge.add_argument(
        "--overwrite-images",
        action="store_true",
        dest="overwrite_images",
        help="Deprecated alias for --image-collision overwrite",
    )
    merge.add_argument("--no-copy-yamls", action="store_true", dest="no_copy_yamls",
                       help="Skip copying YAML files linked as [text](x.yaml)")
    merge.add_argument("--yaml-dir", metavar="NAME", dest="yaml_dir",
                       help="Output directory name for linked YAML files (default: same as --image-dir)")
    merge.add_argument("--flatten-yamls", action="store_true", dest="flatten_yamls",
                       help="Copy all linked YAML files into a single flat directory")
    merge.add_argument("--overwrite-yamls", action="store_true", dest="overwrite_yamls",
                       help="When two different YAML files map to the same destination, warn and overwrite "
                            "(default: add _1/_2)")
    merge.add_argument("--no-check", action="store_true", dest="no_check", help="Skip insertmd content drift check even when a check file exists")
    merge.add_argument(
        "--clear-dir-before-merge",
        action="store_true",
        dest="clear_dir_before_merge",
        help="Delete everything inside the image-dir before merging (default: on; asks for "
             "confirmation showing the full path, --yes-clear-dir skips it, recipe clear-dir-before-merge: false disables)",
    )
    merge.add_argument("--force", action="store_true", help="Overwrite existing output files")

    # ── idcollect ──────────────────────────────────────────────────────────
    idcol = sub.add_parser(
        "idcollect",
        parents=[common],
        help="Extract {{#id:...}} markers from a built MD and write an inventory YAML",
    )
    idcol.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    idcol.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    idcol.add_argument("--force", action="store_true", help="Overwrite existing inventory file")

    # ── bookindexcollect ───────────────────────────────────────────────────
    bookidx = sub.add_parser(
        "bookindexcollect",
        parents=[common],
        help="Collect book-index marks ([term]{.index} / {{idx:term:yomi}}) from a built MD and write "
             "the term -> #id block YAML (kind: bookindex)",
    )
    bookidx.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    bookidx.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    bookidx.add_argument("--force", action="store_true", help="Overwrite existing book index file")

    # ── checkgen ───────────────────────────────────────────────────────────
    checkgen = sub.add_parser(
        "checkgen",
        parents=[common],
        help="Generate insertmd content fingerprints (drift-check data) into a separate YAML file",
    )
    checkgen.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    checkgen.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    checkgen.add_argument("--force", action="store_true", help="Overwrite existing check file")

    # ── checkverify ────────────────────────────────────────────────────────
    checkverify = sub.add_parser(
        "checkverify",
        parents=[common],
        help="Verify insertmd content against the check file (no merge); exit 1 on significant drift",
    )
    checkverify.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    checkverify.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")

    # ── idresolve ──────────────────────────────────────────────────────────
    idres = sub.add_parser(
        "idresolve",
        parents=[common],
        help="Resolve {{#id:...}} entries from an inventory YAML and write a resolved ID map",
    )
    idres.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    idres.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    idres.add_argument("--force", action="store_true", help="Overwrite existing resolved file")

    # ── pandoc ─────────────────────────────────────────────────────────────
    pandoc = sub.add_parser(
        "pandoc",
        parents=[common],
        help="Invoke pandoc on the rendered MD to produce PDF (via typst), HTML or reveal.js",
    )
    pandoc.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pandoc.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pandoc.add_argument("--force", action="store_true", help="Overwrite existing output file")
    pandoc.add_argument("--html", action="store_true", help="Output HTML (use htmlfilename, -t html)")
    pandoc.add_argument("--reveal", action="store_true", help="Output reveal.js (use revealfilename, -t revealjs)")

    # ── render ─────────────────────────────────────────────────────────────
    render = sub.add_parser(
        "render",
        parents=[common],
        help="Render merged MD by substituting ID titles and references using a resolved ID map",
    )
    render.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    render.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    render.add_argument("--force", action="store_true", help="Overwrite existing rendered file")

    # ── pptmerge ───────────────────────────────────────────────────────────
    pptmerge = sub.add_parser(
        "pptmerge",
        parents=[common],
        help="Merge multiple PowerPoint files according to a YAML recipe",
    )
    pptmerge.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pptmerge.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pptmerge.add_argument("--force", action="store_true", help="Overwrite existing output file")
    pptmerge.add_argument("--rebuild", action="store_true", help="Rebuild even when the merged pptx is newer than every input (ignore incremental timestamp skip)")
    pptmerge.add_argument("--deletecsl", choices=["on", "off"], dest="delete_csl", metavar="on|off", help="結合済み pptx の CSL 処理: on=#CSL# を含むスライドを削除 / off=マーカー文字列のみ除去（recipe indexer.deletecsl を上書き）。個別 pptx には影響しない")
    pptmerge.add_argument("--deletecsp", choices=["on", "off"], dest="delete_csp", metavar="on|off", help="Delete shapes containing #CSP# marker (overrides recipe indexer.deletecsp)")
    pptmerge.add_argument("--pptxnumbering", choices=["no", "chapter_section", "chapt_section", "section", "idresolve"], dest="pptxnumbering", help="Numbering algorithm (overrides recipe indexer.pptxnumbering)")
    pptmerge.add_argument("--no-check", action="store_true", dest="no_check", help="Skip insertpptx content drift check even when a check file exists")
    pptmerge.add_argument("--preprocess", action="store_true", help="Preprocess each procedure insertpptx source pptx (single-file pptmerge, slides:all) and merge the preprocessed copies. 一般マーカー処理（--deletecsp 等）と recipe vars のみ適用し #CSL# は残す。Deleted when the command ends (also on failure, even with --keep-work) unless --keep-preprocessed")

    # ── crop ───────────────────────────────────────────────────────────────
    crop = sub.add_parser(
        "crop",
        parents=[common],
        help="Crop images whose filenames contain a RANGE suffix __{L}_{T}_{R}_{B}",
    )
    crop.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    crop.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    crop.add_argument("--force", action="store_true", help="Overwrite existing output files")

    # ── crop_to_pdf ────────────────────────────────────────────────────────
    c2p = sub.add_parser(
        "crop_to_pdf",
        parents=[common],
        help="Run crop → merge → idcollect → bookindexcollect → idresolve → render → pandoc in sequence",
    )
    c2p.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    c2p.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    c2p.add_argument("--force", action="store_true", help="Overwrite existing output files")
    c2p.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")

    # ── pptimgexport ───────────────────────────────────────────────────────
    pptimgexport = sub.add_parser(
        "pptimgexport",
        parents=[common],
        help="Export cropped PDF images from PPTX slides using note-driven export-image-mode",
    )
    pptimgexport.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pptimgexport.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pptimgexport.add_argument("--force", action="store_true", help="Overwrite existing output files")
    pptimgexport.add_argument("--closepptx", action="store_true", help="Close PDF document after processing")

    # ── pptmdexport ────────────────────────────────────────────────────────
    pptmdexport = sub.add_parser(
        "pptmdexport",
        parents=[common],
        help="Export MD text blocks from PPTX slide notes to files using note-driven export-note",
    )
    pptmdexport.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pptmdexport.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pptmdexport.add_argument("--force", action="store_true", help="Overwrite existing output files")
    pptmdexport.add_argument("--closepptx", action="store_true", help="Close PPTX after processing")
    pptmdexport.add_argument(
        "--latex-check", choices=["off", "warn", "error"], default=None, dest="latex_check",
        help="Detect raw pandoc passthrough ({=latex}/{=html} etc.) in extracted MD blocks: warn (log only) | error (skip that file, exit non-zero) | off. Overrides recipe pptmdexport.latex_check (default: warn)",
    )

    # ── pptyamlexport ──────────────────────────────────────────────────────
    pptyamlexport = sub.add_parser(
        "pptyamlexport",
        parents=[common],
        help="Export diagram-definition YAML from PPTX slide notes, resolving 'auto' slot "
             "coordinates from named shapes relative to the baseframe shape",
    )
    pptyamlexport.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pptyamlexport.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pptyamlexport.add_argument("--force", action="store_true", help="Overwrite existing output files")
    pptyamlexport.add_argument("--closepptx", action="store_true", help="Close PPTX after processing")

    # ── puremd ─────────────────────────────────────────────────────────────
    puremd = sub.add_parser(
        "puremd",
        parents=[common],
        help="Generate plain GFM (shared by transfer / notecomexport / GitHub): strip LaTeX raw "
             "blocks and lower semantic constructs to GFM. Pandoc image attributes are kept",
    )
    puremd.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    puremd.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    puremd.add_argument("--force", action="store_true", help="Overwrite existing output file")

    # ── githubmd ───────────────────────────────────────────────────────────
    githubmd = sub.add_parser(
        "githubmd",
        parents=[common],
        help="Convert the puremd MD into GitHub-ready MD (output.githubmdfilename): images with "
             "{ width=.. } become <img width=..>; attributes GitHub cannot express are dropped",
    )
    githubmd.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    githubmd.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    githubmd.add_argument("--force", action="store_true", help="Overwrite existing output file")

    # ── ppt_to_pdf ─────────────────────────────────────────────────────────
    p2p = sub.add_parser(
        "ppt_to_pdf",
        parents=[common],
        help="Run pptpdfexport → pptimgexport → pptmdexport → merge → idcollect → bookindexcollect → idresolve → render → pandoc in sequence",
    )
    p2p.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    p2p.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    p2p.add_argument("--force", action="store_true", help="Overwrite existing output files")
    p2p.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX")
    p2p.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps")
    p2p.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="[非推奨/無視] パイプラインでは CSL 処理を行わないため効果がない。指定すると警告する")
    p2p.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Preprocess: delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective only with --preprocess")
    p2p.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")

    # ── ppt_to_transfer ───────────────────────────────────────────────────
    p2t = sub.add_parser(
        "ppt_to_transfer",
        parents=[common],
        help="Run pptpdfexport → pptimgexport → pptmdexport → merge → idcollect → idresolve → render → puremd → transfer in sequence",
    )
    p2t.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    p2t.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    p2t.add_argument("--force", action="store_true", help="Overwrite existing output files")
    p2t.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX")
    p2t.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps")
    p2t.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="[非推奨/無視] パイプラインでは CSL 処理を行わないため効果がない。指定すると警告する")
    p2t.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Preprocess: delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective only with --preprocess")
    p2t.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")
    p2t.add_argument(
        "--source", choices=["puremd", "rendered", "merged"], dest="source",
        help="Transfer source MD: puremd (puremdfilename, default) | rendered (renderedfilename) | merged (mdfilename). Overrides transfer.inputmd",
    )

    # ── ppt_to_puremd ─────────────────────────────────────────────────────
    p2pm = sub.add_parser(
        "ppt_to_puremd",
        parents=[common],
        help="Run pptpdfexport → pptimgexport → pptmdexport → merge → idcollect → idresolve → render → puremd in sequence (ppt_to_transfer without the trailing transfer step; puremd MD is the deliverable)",
    )
    p2pm.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    p2pm.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    p2pm.add_argument("--force", action="store_true", help="Overwrite existing output files")
    p2pm.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX")
    p2pm.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps")
    p2pm.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="[非推奨/無視] パイプラインでは CSL 処理を行わないため効果がない。指定すると警告する")
    p2pm.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Preprocess: delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective only with --preprocess")
    p2pm.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")
    p2pm.add_argument("--transfer", action="store_true", help="Run transfer as the last step: copy the puremd MD (output.puremdfilename) and its images to transfer.dataentry_input (needs the transfer: section)")

    # ── ppt_to_githubmd ───────────────────────────────────────────────────
    p2gh = sub.add_parser(
        "ppt_to_githubmd",
        parents=[common],
        help="Run pptpdfexport → pptimgexport → pptmdexport → merge → idcollect → idresolve → render → puremd → githubmd in sequence (GitHub-ready MD is the deliverable)",
    )
    p2gh.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    p2gh.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    p2gh.add_argument("--force", action="store_true", help="Overwrite existing output files")
    p2gh.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX")
    p2gh.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps")
    p2gh.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="[非推奨/無視] パイプラインでは CSL 処理を行わないため効果がない。指定すると警告する")
    p2gh.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Preprocess: delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective only with --preprocess")
    p2gh.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")
    p2gh.add_argument("--transfer", action="store_true", help="Run transfer as the last step: copy the GitHub MD (output.githubmdfilename) and its images to transfer.dataentry_input (needs the transfer: section)")

    # ── ppt_build ─────────────────────────────────────────────────────────
    pb = sub.add_parser(
        "ppt_build",
        parents=[common],
        help="Run pptpdfexport → … → render once, then only the selected outputs (--pdf / --puremd / --githubmd / --notecom / --transfer / --pptx); with no MD output, stop after render and keep the rendered MD",
    )
    pb.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pb.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pb.add_argument("--force", action="store_true", help="Overwrite existing output files")
    pb.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX (with --pptx, also rebuild the merged pptx like pptmerge --rebuild)")
    pb.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps (with --pptx, the pptmerge step also preprocesses its insertpptx sources like pptmerge --preprocess)")
    pb.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="--pptx の pptmerge にだけ効く: 結合済み pptx の CSL 処理 on=#CSL# スライド削除 / off=マーカー文字列のみ除去（recipe indexer.deletecsl を上書き）。--pptx なしでは無視して警告する")
    pb.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective with --preprocess and/or --pptx (applied to the merged pptx)")
    pb.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt); with --pptx, also the insertpptx drift check")
    pb.add_argument("--pptxnumbering", choices=["no", "chapter_section", "chapt_section", "section", "idresolve"], dest="pptxnumbering", help="--pptx の pptmerge の番号付け方法（recipe indexer.pptxnumbering を上書き）。--pptx なしでは無視して警告する")
    pb_out = pb.add_argument_group("outputs (no MD output = stop after render, rendered MD is the deliverable)")
    pb_out.add_argument("--pdf", action="store_true", help="PDF via pandoc (output.pdffilename), like ppt_to_pdf")
    pb_out.add_argument("--puremd", action="store_true", help="puremd MD (output.puremdfilename), like ppt_to_puremd")
    pb_out.add_argument("--githubmd", action="store_true", help="GitHub MD (output.githubmdfilename), like ppt_to_githubmd")
    pb_out.add_argument("--notecom", action="store_true", help="note.com posting YAML (output.notecomyamlfilename), like ppt_to_notecom")
    pb_out.add_argument("--transfer", action="store_true", help="Copy the GitHub MD (with --githubmd) or else the puremd MD and its images to transfer.dataentry_input (needs the transfer: section)")
    pb_out.add_argument("--pptx", action="store_true", help="Merged pptx (output.pptxfilename) via pptmerge with the same recipe, like running pptmerge. Runs after idresolve (pptxnumbering: idresolve works) and before pandoc; when.command is matched as pptmerge. Windows + PowerPoint only")
    pb.add_argument(
        "--source", choices=["puremd", "githubmd", "rendered", "merged"], dest="source",
        help="Transfer source MD override (wins over transfer.inputmd). Effective only with --transfer",
    )

    # ── transfer ──────────────────────────────────────────────────────────
    transfer = sub.add_parser(
        "transfer",
        parents=[common],
        help="Copy rendered MD and images to a dataentry input directory for static site generation",
    )
    transfer.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    transfer.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    transfer.add_argument("--force", action="store_true", help="Overwrite existing output files")
    transfer.add_argument(
        "--source", choices=["puremd", "githubmd", "rendered", "merged"], dest="source",
        help="Transfer source MD: puremd (puremdfilename) | githubmd (githubmdfilename) | rendered (renderedfilename) | merged (mdfilename). Overrides transfer.inputmd",
    )

    # ── notecomexport ────────────────────────────────────────────────────────
    notecomexport = sub.add_parser(
        "notecomexport",
        parents=[common],
        help="Convert the puremd-processed MD (frontmatter + GFM) into a note.com posting YAML for tools/notecom_autopilot.py",
    )
    notecomexport.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    notecomexport.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    notecomexport.add_argument("--force", action="store_true", help="Overwrite existing output file")
    notecomexport.add_argument(
        "--source", choices=["puremd", "rendered", "merged"], dest="source",
        help="Source MD: puremd (puremdfilename, default) | rendered (renderedfilename) | merged (mdfilename). Overrides notecomexport.inputmd",
    )

    # ── ppt_to_notecom ───────────────────────────────────────────────────────
    p2n = sub.add_parser(
        "ppt_to_notecom",
        parents=[common],
        help="Run pptpdfexport → pptimgexport → pptmdexport → merge → idcollect → idresolve → render → puremd → notecomexport in sequence (note.com posting YAML is the deliverable; puremd MD is kept)",
    )
    p2n.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    p2n.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    p2n.add_argument("--force", action="store_true", help="Overwrite existing output files")
    p2n.add_argument("--rebuild", action="store_true", help="Force the pptpdfexport step to rebuild PDFs even when newer than the source PPTX")
    p2n.add_argument("--preprocess", action="store_true", help="Preprocess each source.cropsrc.pptx (single-file pptmerge, slides:all) and use the preprocessed pptx for the pptx-consuming steps")
    p2n.add_argument("--deletecsl", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csl", metavar="[on|off]", help="[非推奨/無視] パイプラインでは CSL 処理を行わないため効果がない。指定すると警告する")
    p2n.add_argument("--deletecsp", nargs="?", const="on", choices=["on", "off"], default=None, dest="delete_csp", metavar="[on|off]", help="Preprocess: delete shapes containing #CSP#. Bare flag = on; 'off' forces off; omitted = recipe indexer.deletecsp. Effective only with --preprocess")
    p2n.add_argument("--no-check", action="store_true", dest="no_check", help="Skip the pre-merge insertmd drift check (no confirmation prompt)")
    p2n.add_argument(
        "--source", choices=["puremd", "rendered", "merged"], dest="source",
        help="notecomexport source MD: puremd (puremdfilename, default) | rendered (renderedfilename) | merged (mdfilename). Overrides notecomexport.inputmd",
    )

    # ── validate ──────────────────────────────────────────────────────────
    validate = sub.add_parser(
        "validate",
        parents=[common],
        help="レシピ YAML の整合性を検査し、未知のキーを警告する",
    )
    validate.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    validate.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    validate.add_argument("--strict", action="store_true", help="未知のキーがあれば終了コード 1 を返す")
    validate.add_argument("--list-params", action="store_true", dest="list_params", help="params: で宣言された切り替え（--var）の一覧を表示する")

    # ── explain ────────────────────────────────────────────────────────────
    explain = sub.add_parser(
        "explain",
        parents=[common],
        help="条件（when: / group / {{#if}}）を展開した procedure を採用／除外の理由つきで表示する",
    )
    explain.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    explain.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    explain.add_argument("--command", dest="for_command", metavar="NAME",
                         help="when.command / not_command をこのサブコマンド名で判定する（省略時は未評価）")
    explain.add_argument("--matrix", action="append", metavar="NAME[=a,b]", default=None,
                         help="変数の値ごとに結果が変わる項目だけを並べる（params: の values/bool、"
                              "または NAME=a,b で値を指定。繰り返すと全組み合わせ）")
    explain.add_argument("--blocks", action="store_true",
                         help="採用された insertmd の {{#if}} ブロックの判定も表示する")

    # ── pptpdfexport ───────────────────────────────────────────────────────
    pptpdfexport = sub.add_parser(
        "pptpdfexport",
        parents=[common],
        help="Export PPTX to PDF using PowerPoint COM automation (Windows only)",
    )
    pptpdfexport.add_argument("input", nargs="?", metavar="INPUT", help="Input YAML file")
    pptpdfexport.add_argument("--workdir", "-w", metavar="DIR", help="Base directory for relative paths")
    pptpdfexport.add_argument("--force", action="store_true", help="Overwrite existing output PDF")
    pptpdfexport.add_argument("--rebuild", action="store_true", help="Rebuild even when the output PDF is newer than the source PPTX (ignore timestamp skip)")
    pptpdfexport.add_argument("--closepptx", action="store_true", help="Close PowerPoint presentation after export")
    pptpdfexport.add_argument("--ppquit", action="store_true", help="Quit PowerPoint after export")

    # ── pptdeletecsl ───────────────────────────────────────────────────────
    pptdeletecsl = sub.add_parser(
        "pptdeletecsl",
        parents=[common],
        help="既存 pptx（マージ後ファイル）の #CSL# を単独で処理する。入力は YAML ではなく pptx",
    )
    pptdeletecsl.add_argument("input", nargs="?", metavar="PPTX", help="処理対象の pptx ファイル")
    pptdeletecsl.add_argument(
        "--output", "-o", metavar="PPTX",
        help="出力先 pptx。省略時は入力ファイルを直接書き換える（in-place）",
    )
    pptdeletecsl.add_argument(
        "--mode", choices=["delete", "strip"], default="delete", metavar="delete|strip",
        help="delete=#CSL# を含むスライドを削除（既定） / strip=スライドは残しマーカー文字列のみ除去",
    )
    pptdeletecsl.add_argument("--force", action="store_true", help="--output の既存ファイルを上書きする")

    return root


# Subcommands that actually honor --keep-work; others accept it but ignore with a warning.
_KEEP_WORK_SUBCOMMANDS = {"ppt_build", "ppt_to_pdf", "ppt_to_transfer", "ppt_to_puremd", "ppt_to_githubmd", "ppt_to_notecom"}
# Subcommands that have --preprocess (and so honor --keep-preprocessed).
_KEEP_PREPROCESSED_SUBCOMMANDS = _KEEP_WORK_SUBCOMMANDS | {"pptmerge"}
# Subcommands that run merge (and so clear-dir-before-merge); --yes-clear-dir is ignored elsewhere.
_YES_CLEAR_DIR_SUBCOMMANDS = _KEEP_WORK_SUBCOMMANDS | {"merge", "crop_to_pdf"}


def main() -> None:
    from md_merge._output import start_timer
    start_timer()
    parser = _make_parser()
    args = parser.parse_args()

    if getattr(args, "keep_work", False) and args.subcommand not in _KEEP_WORK_SUBCOMMANDS:
        import logging
        from md_merge._output import setup_logging
        setup_logging(getattr(args, "log_level", "info"))
        logging.warning(
            "--keep-work は %s では効果がありません。無視して続行します。", args.subcommand
        )

    if getattr(args, "keep_preprocessed", False) and args.subcommand not in _KEEP_PREPROCESSED_SUBCOMMANDS:
        import logging
        from md_merge._output import setup_logging
        setup_logging(getattr(args, "log_level", "info"))
        logging.warning(
            "--keep-preprocessed は %s では効果がありません（--preprocess がない）。無視して続行します。", args.subcommand
        )

    if getattr(args, "yes_clear_dir", False) and args.subcommand not in _YES_CLEAR_DIR_SUBCOMMANDS:
        import logging
        from md_merge._output import setup_logging
        setup_logging(getattr(args, "log_level", "info"))
        logging.warning(
            "--yes-clear-dir は %s では効果がありません（merge を含まない）。無視して続行します。", args.subcommand
        )

    if args.constants:
        from md_merge.merge._recipe import init_cli_constants
        init_cli_constants(args.constants)

    if getattr(args, "cli_vars", None):
        from md_merge._condblock import parse_cli_vars
        from md_merge.merge._recipe import init_cli_vars
        try:
            init_cli_vars(parse_cli_vars(args.cli_vars))
        except ValueError as exc:
            import logging
            from md_merge._output import setup_logging
            setup_logging(getattr(args, "log_level", "info"))
            logging.error("%s", exc)
            sys.exit(2)

    # レシピの version と procedure 記法の不整合は、どのサブコマンドでもトレースバックなしで終了する
    try:
        match args.subcommand:
            case "merge":
                code = run_merge(args)
            case "idcollect":
                code = run_idcollect(args)
            case "bookindexcollect":
                code = run_bookindexcollect(args)
            case "checkgen":
                code = run_checkgen(args)
            case "checkverify":
                code = run_checkverify(args)
            case "idresolve":
                code = run_idresolve(args)
            case "pandoc":
                code = run_pandoc(args)
                if code == 0 and not getattr(args, "json", False) and not getattr(args, "dry_run", False):
                    from md_merge._output import print_done
                    print_done("pandoc")
            case "render":
                code = run_render(args)
            case "puremd":
                code = run_puremd(args)
            case "githubmd":
                code = run_githubmd(args)
            case "pptmerge":
                code = run_pptmerge(args)
            case "crop":
                code = run_crop(args)
            case "crop_to_pdf":
                code = run_crop_to_pdf(args)
            case "pptimgexport":
                code = run_pptimgexport(args)
            case "pptmdexport":
                code = run_pptmdexport(args)
            case "pptyamlexport":
                code = run_pptyamlexport(args)
            case "ppt_to_pdf":
                code = run_ppt_to_pdf(args)
            case "pptpdfexport":
                code = run_pptpdfexport(args)
            case "pptdeletecsl":
                code = run_pptdeletecsl(args)
            case "ppt_to_transfer":
                code = run_ppt_to_transfer(args)
            case "ppt_to_puremd":
                code = run_ppt_to_puremd(args)
            case "ppt_to_githubmd":
                code = run_ppt_to_githubmd(args)
            case "ppt_build":
                code = run_ppt_build(args)
            case "transfer":
                code = run_transfer(args)
            case "notecomexport":
                code = run_notecomexport(args)
            case "ppt_to_notecom":
                code = run_ppt_to_notecom(args)
            case "validate":
                code = run_validate(args)
            case "explain":
                code = run_explain(args)
            case _:
                parser.print_help()
                code = 2
    except ProcedureNotationError as exc:
        import logging
        logging.error("%s", exc)
        code = EXIT_FAILURE

    sys.exit(code)


if __name__ == "__main__":
    main()
