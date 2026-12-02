"""Auto-discovery of exporter/workflow/analyzer modules."""

import argparse
import importlib
import pkgutil

MAPPING = {
    # Aliases: new module-derived names -> explicit CLI names (causes discovery to skip duplicates)
    "analyze-consistency": "report-consistency",
    "analyze-driver-laps": "extract-driver-laps",
    "import-sqlite-dump": "import-dump",
    "refresh-org-cache": "sync-org",
    "export-full-dump": "export-dump",
}

def discover_modules():
    found = []
    for pkg_name, category in (
        ("speedhive.exporters", "exporters"),
        ("speedhive.workflows", "workflows"),
        ("speedhive.analyzers", "analyzers"),
    ):
        try:
            pkg = importlib.import_module(pkg_name)
        except Exception:
            continue
        if not hasattr(pkg, "__path__"):
            continue
        for finder, name, ispkg in pkgutil.iter_modules(pkg.__path__):
            full_name = f"{pkg_name}.{name}"
            try:
                mod = importlib.import_module(full_name)
            except Exception:
                continue
            if hasattr(mod, "main") and callable(getattr(mod, "main")):
                cmd = name.replace("_", "-")
                cmd = MAPPING.get(cmd, cmd)
                found.append((cmd, mod, category))
    return found

def register_discovered(subparsers):
    """Add one subcommand per discovered module that has no explicit command.

    Everything after the command name is handed to the module's own
    ``main(argv)`` untouched (its own parser, flags and ``--help``), so these
    commands behave exactly like running the module directly.
    """
    for cmd, mod, cat in discover_modules():
        if cmd in subparsers.choices:
            continue
        summary = (mod.__doc__ or "").strip().splitlines()
        help_text = summary[0].rstrip(".") if summary else f"{cat} ({cmd})"
        try:
            sp = subparsers.add_parser(cmd, help=help_text, add_help=False, prefix_chars="\0")
        except Exception:
            continue
        sp.add_argument("extra_args", nargs=argparse.REMAINDER)
        sp.set_defaults(_module=mod)
