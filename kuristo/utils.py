import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import jinja2
import networkx as netx
import yaml
from jinja2 import Environment, TemplateSyntaxError

from kuristo.exceptions import UserException
from kuristo.workflow import JobSpec

RUN_DIR_PATTERN = re.compile(r"\d{8}-\d{6}")


def find_kuristo_root(start_path=None):
    """
    Search up from start_path (or cwd) to find the first directory containing `.kuristo/`
    """
    current = Path(start_path or Path.cwd()).resolve()

    for parent in [current] + list(current.parents):
        if (parent / ".kuristo").is_dir():
            return parent / ".kuristo"

    return None


def get_default_core_limit():
    if sys.platform == "darwin":
        try:
            # Apple Silicon: performance cores
            output = subprocess.check_output(
                ["sysctl", "-n", "hw.perflevel0.physicalcpu"], text=True
            )
            perf_cores = int(output.strip())
            return max(perf_cores, 1)
        except Exception:
            pass  # fallback below
    return os.cpu_count() or 1


def resolve_path(path_str: str | None, cwd: str | None):
    """
    Resolve path

    Parameters:
        path_str (str) Relative or absolute path to resolve
        cwd (str) Current working directory
    """
    if path_str is None:
        raise ValueError("Could not resolve `None` path")

    if os.path.isabs(path_str):
        return path_str

    base = cwd or os.getcwd()
    return os.path.abspath(os.path.join(base, path_str))


def create_run_output_dir(base_log_dir: Path, sub_dir=None) -> Path:
    """
    Create a directory for log files

    @param base_log_dir Base directory that stores the information with runs, i.e. `.kuristo-out`
    @param sub_dir Optional parameter that can specify the sub-directory name. If `None` date time stamp is used.
    """
    runs_dir = base_log_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    if sub_dir is None:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    elif RUN_DIR_PATTERN.match(sub_dir):
        timestamp = sub_dir
    else:
        raise UserException("run-id must have the YYYYmmDD-HHMMSS pattern")
    run_dir = runs_dir / timestamp
    run_dir.mkdir(exist_ok=True)
    return run_dir


def prune_old_runs(log_dir: Path, keep_last_n: int):
    runs_dir = log_dir / "runs"
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and RUN_DIR_PATTERN.match(d.name)]
    run_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    for old_run in run_dirs[keep_last_n:]:
        # Skip deletion if run is tagged
        if is_run_tagged(log_dir, old_run.name):
            continue
        shutil.rmtree(old_run)


def update_latest_symlink(log_dir: Path, latest_run_dir: Path):
    """
    Create or update a symlink named 'latest' inside base_log_dir that points to latest_run_dir.
    """
    runs_dir = log_dir / "runs"
    latest_link = runs_dir / "latest"
    if latest_link.exists() or latest_link.is_symlink():
        latest_link.unlink()
    relative_target = latest_run_dir.relative_to(runs_dir)
    latest_link.symlink_to(relative_target, target_is_directory=True)


TAG_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9._-]+$")


def validate_tag_name(tag_name: str) -> bool:
    """Validate tag name against allowed pattern"""
    return TAG_NAME_PATTERN.match(tag_name) is not None


def create_tag(log_dir: Path, tag_name: str, run_id: str):
    """Create a tag (symlink) pointing to a run directory"""
    if not validate_tag_name(tag_name):
        raise UserException(
            f"Invalid tag name '{tag_name}'. Must contain only letters, numbers, dots, hyphens, and underscores."
        )

    runs_dir = log_dir / "runs"
    tags_dir = log_dir / "tags"
    tags_dir.mkdir(exist_ok=True)

    # Verify run exists
    run_dir = runs_dir / run_id
    if not run_dir.exists():
        raise UserException(f"Run '{run_id}' does not exist")

    # Create or update tag
    tag_path = tags_dir / tag_name
    if tag_path.exists() or tag_path.is_symlink():
        tag_path.unlink()

    relative_target = Path("..") / "runs" / run_id
    tag_path.symlink_to(relative_target, target_is_directory=True)


def delete_tag(log_dir: Path, tag_name: str):
    """Delete a tag (symlink only, not the run)"""
    tags_dir = log_dir / "tags"
    tag_path = tags_dir / tag_name

    if not tag_path.exists() and not tag_path.is_symlink():
        raise UserException(f"Tag '{tag_name}' does not exist")

    tag_path.unlink()


def list_tags(log_dir: Path) -> list:
    """List all tags and their target run IDs. Returns [(tag_name, run_id), ...]"""
    tags_dir = log_dir / "tags"
    if not tags_dir.exists():
        return []

    tags = []
    for tag_path in tags_dir.iterdir():
        if tag_path.is_symlink():
            try:
                target = tag_path.resolve()
                run_id = target.name
                tags.append((tag_path.name, run_id))
            except Exception:
                # Broken symlink, skip
                pass

    tags.sort(key=lambda x: x[0])  # Sort by tag name
    return tags


def get_tags_for_run(log_dir: Path, run_id: str) -> list:
    """Get all tag names pointing to a specific run"""
    all_tags = list_tags(log_dir)
    return [tag_name for tag_name, target_run_id in all_tags if target_run_id == run_id]


def is_run_tagged(log_dir: Path, run_id: str) -> bool:
    """Check if a run has any tags"""
    return len(get_tags_for_run(log_dir, run_id)) > 0


def get_run_output_dir(log_dir: Path, run_id: str) -> Path:
    """
    Get the path to a specific run's output directory.
    """
    runs_dir = log_dir / "runs"
    run_dir = runs_dir / run_id
    return run_dir


def get_latest_run_dirs(log_dir: Path) -> list[Path]:
    """
    Get a list of run directories, sorted by modification time (newest first).
    """
    runs_dir = log_dir / "runs"
    if not runs_dir.exists():
        return []
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and RUN_DIR_PATTERN.match(d.name)]
    run_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    return run_dirs


def resolve_run_id(log_dir: Path, run_id: str) -> str:
    """
    Resolve a run ID (which may be an alias like a tag or "latest-N") to the actual run ID.
    """
    runs_dir = log_dir / "runs"

    # Handle "latest" alias
    if run_id == "latest":
        latest_link = runs_dir / "latest"
        if latest_link.is_symlink():
            try:
                return latest_link.resolve().name
            except Exception:
                pass  # Broken symlink, fall through to other resolution methods

    # Handle "latest-N" aliases
    if run_id.startswith("latest-") and run_id[len("latest-") :].isdigit():
        offset = int(run_id[len("latest-") :])
        latest_runs = get_latest_run_dirs(log_dir)
        if offset < len(latest_runs):
            return latest_runs[offset].name
        else:
            raise UserException(
                f"Run alias '{run_id}' not found (only {len(latest_runs)} runs available)."
            )

    # Handle tags (symlinks in tags_dir)
    tags_dir = log_dir / "tags"
    tag_path = tags_dir / run_id
    if tag_path.is_symlink():
        try:
            target = tag_path.resolve()
            return target.name
        except Exception:
            pass  # Broken symlink, fall through

    # If it's none of the above, assume it's a direct run ID
    return run_id


class KuristoJinjaEnvironment(Environment):
    def getattr(self, obj, attribute):
        if isinstance(obj, dict) and attribute in obj:
            return obj[attribute]
        return super().getattr(obj, attribute)


_jinja_env = KuristoJinjaEnvironment()


def normalize_template_text(text: str) -> str:
    normalized = text.replace("${{", "{{")
    normalized = re.sub(
        r"\b(matrix|steps)\.([a-zA-Z0-9_]+-[a-zA-Z0-9_-]*)",
        r"\1['\2']",
        normalized,
    )
    return normalized


def interpolate_str(text: str, variables: dict) -> str:
    if "${{" not in text and "{{" not in text:
        if variables is None:
            raise TypeError("variables cannot be None")
        return text
    normalized = normalize_template_text(text)
    template = _jinja_env.from_string(normalized)
    return template.render(**variables)


def interpolate_value(value, variables: dict):
    """
    Recursively interpolate variables in any value type.

    Supports strings (using Jinja2), lists, and dicts.
    Other types are returned unchanged.
    If a variable is undefined, it is replaced with an empty string
    """
    if isinstance(value, str):
        try:
            stripped = value.strip()
            if stripped.startswith("${{") and stripped.endswith("}}") and value.count("${{") == 1:
                inner = stripped[3:-2].strip()
                normalized_inner = re.sub(
                    r"\b(matrix|steps)\.([a-zA-Z0-9_]+-[a-zA-Z0-9_-]*)",
                    r"\1['\2']",
                    inner,
                )
                expr = _jinja_env.compile_expression(normalized_inner, undefined_to_none=False)
                res = expr(**variables)
                if isinstance(res, jinja2.runtime.Undefined):
                    return ""
                return res
            else:
                return interpolate_str(value, variables)
        except TemplateSyntaxError as exp:
            raise UserException(
                f"Jinja template syntax error in expression '{value}': {exp.message}"
            )
        except Exception:
            # If other interpolation runtime errors fail, return original
            return value
    elif isinstance(value, list):
        return [interpolate_value(item, variables) for item in value]
    elif isinstance(value, dict):
        return {key: interpolate_value(val, variables) for key, val in value.items()}
    else:
        return value


def minutes_to_hhmmss(minutes: int) -> str:
    """
    Convert minutes into "H:MM:SS"

    @param minutes Number of minutes to convert
    @return String formatted as "H:MM:SS"
    """
    hours = minutes // 60
    mins = minutes % 60
    seconds = 0
    return f"{hours:0d}:{mins:02d}:{seconds:02d}"


def human_time(seconds: float) -> str:
    """
    Convert time to human form

    @param seconds Number of seconds
    @return <H>h <M>m <S>s
    """
    hours, rem = divmod(seconds, 3600)
    minutes, seconds = divmod(rem, 60)

    parts = []
    if hours:
        parts.append(f"{int(hours)}h")
    if minutes:
        parts.append(f"{int(minutes)}m")
    parts.append(f"{seconds:.2f}s")

    return " ".join(parts)


def read_report(path):
    try:
        with open(path, "r") as f:
            try:
                return yaml.safe_load(f)
            except yaml.YAMLError as exp:
                raise UserException(f"Failed to parse report file {path}: {exp}")
    except FileNotFoundError:
        raise UserException(f"Report file not found: {path}")
    except OSError as exp:
        raise UserException(f"Error reading report file {path}: {exp}")


def build_filters(args):
    filters = []
    if args.failed:
        filters.append("failed")
    if args.skipped:
        filters.append("skipped")
    if args.passed:
        filters.append("success")
    return filters


def scalar_or_list(kwargs: dict, name: str):
    """
    Look at kwargs for "parameter" `name` and return it either as a `float` or
    a list of `float`s.
    """
    if kwargs[name] is None:
        raise ValueError(f"{name} is required")
    if isinstance(kwargs[name], (list, tuple)):
        return [float(x) for x in kwargs[name]]
    else:
        return float(kwargs[name])


def render_job_name(spec: JobSpec, matrix):
    if spec.name is None:
        return interpolate_str(spec.id, {"matrix": matrix})
    else:
        return interpolate_str(spec.name, {"matrix": matrix})


def determine_shell_use(cmd: str | list):
    """
    If `cmd` is a string, we return `cmd` and `True`
    If `cmd` is a list, we return `cmd and `False`

    The return values can be used in a call to `subprocess.Popen`
    """
    if isinstance(cmd, str):
        return cmd, True
    else:
        return cmd, False


def make_shell_string(cmd: str | list):
    """
    Turn `cmd` into a string if it is a `list`

    Use when you need the commond line as string for string processing
    """
    if isinstance(cmd, list):
        return shlex.join(cmd)
    else:
        return cmd


def topological_sort(graph: netx.DiGraph):
    """
    Sort graph nodes topologically

    @param graph Graph to sort
    @return List of topologically sorted nodes
    """
    try:
        return list(netx.topological_sort(graph))
    except netx.NetworkXUnfeasible:
        return list(graph.nodes)
