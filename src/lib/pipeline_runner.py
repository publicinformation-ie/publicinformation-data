import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from lib.step_journal import partial_path


def is_stale(step_out, prev_out):
    # A partial file means an interrupted run: never "up to date".
    if not step_out.exists() or partial_path(step_out).exists():
        return True
    if prev_out is not None and prev_out.exists():
        return prev_out.stat().st_mtime > step_out.stat().st_mtime
    return False


def resolve_step_index(steps, name):
    """Index of ``name`` in ``steps``, matching a cross-pipeline reference by
    its step basename ("--to find_local_authorities" selects
    "/pipelines/minutes_pipeline/steps/find_local_authorities").

    Returns None if absent and raises SystemExit naming an ambiguous match.
    """
    if name in steps:
        return steps.index(name)
    matches = [
        (i, step) for i, step in enumerate(steps)
        if step.startswith("/") and Path(step).name == name
    ]
    if len(matches) == 1:
        return matches[0][0]
    if len(matches) > 1:
        paths = ", ".join(step for _, step in matches)
        sys.exit(f"Error: step name '{name}' is ambiguous: {paths}")
    return None


def step_environment(pipeline_dir, src_path):
    """Environment for a step's subprocess, without any remote database settings.

    A pipeline run never writes to a remote database: production belongs to
    publicinformation-web, and db_upload refuses it. Without DATABASE_URL,
    db_upload fills local.db at the repo root.
    """
    env = {**os.environ, "PYTHONPATH": f"{pipeline_dir}{os.pathsep}{src_path}"}
    if env.get("DATABASE_URL", "").startswith(("libsql:", "http:", "https:")):
        del env["DATABASE_URL"]
        env.pop("DATABASE_AUTH_TOKEN", None)
    return env


def main():
    parser = argparse.ArgumentParser(description="Pipeline runner")
    parser.add_argument("pipeline_dir", nargs="?", default=".",
                        help="Path to the pipeline directory")
    parser.add_argument("--force", action="store_true", help="Re-run all steps regardless of staleness")
    parser.add_argument("--from", dest="from_step", metavar="STEP", help="Resume from this step")
    parser.add_argument("--to", dest="to_step", metavar="STEP", help="Stop after this step (inclusive)")
    parser.add_argument("--stop-on-error", action="store_true", help="Halt pipeline on first non-zero exit code")
    parser.add_argument("--verbose", action="store_true", help="Pass --verbose to each step")
    parser.add_argument("--public-body", type=int, default=None, dest="public_body",
                        help="Scope all steps to this public body ID only")
    parser.add_argument("--doc", default=None, dest="doc",
                        help="Scope all steps to this document slug only "
                             "(document_pipeline)")
    args = parser.parse_args()

    pipeline_dir = Path(args.pipeline_dir).resolve()
    # Pipelines live at <repo_root>/pipelines/<name>/, so repo_root is two levels up
    repo_root = pipeline_dir.parent.parent
    config = json.loads((pipeline_dir / "pipeline.json").read_text())
    steps = config["steps"]
    always_run = set(config.get("always_run", []))
    input_steps = config.get("input_steps", {})

    if args.from_step is not None:
        from_index = resolve_step_index(steps, args.from_step)
        if from_index is None:
            sys.exit(f"Error: --from step '{args.from_step}' not found in pipeline steps")
    else:
        from_index = None
    if args.to_step is not None:
        to_index = resolve_step_index(steps, args.to_step)
        if to_index is None:
            sys.exit(f"Error: --to step '{args.to_step}' not found in pipeline steps")
    else:
        to_index = None

    start_index = from_index if from_index is not None else 0
    end_index = to_index if to_index is not None else len(steps) - 1
    if end_index < start_index:
        sys.exit(f"Error: --to step '{args.to_step}' precedes --from step '{args.from_step}'")

    if args.public_body is not None:
        body_list_step = config.get("body_list_step", "find_public_bodies")
        # A cross-pipeline reference ("/pipelines/<p>/steps/<s>") is resolved
        # from the repo root; a local step from this pipeline's steps/.
        if body_list_step.startswith("/"):
            bodies_path = repo_root / body_list_step.lstrip("/") / "output.json"
        else:
            bodies_path = pipeline_dir / "steps" / body_list_step / "output.json"
        if not bodies_path.exists():
            sys.exit(f"Error: --public-body requires {body_list_step}/output.json; "
                     f"run {body_list_step} first.")
        bodies_data = json.loads(bodies_path.read_text())
        # body_list_step outputs use an IncrementalWriter "results" key, while
        # the default find_public_bodies output uses "public_bodies".
        bodies = bodies_data.get("results")
        if bodies is None:
            bodies = bodies_data.get("public_bodies", [])
        if not any(b.get("public_body_id") == args.public_body for b in bodies):
            sys.exit(f"Error: public body {args.public_body} not found in "
                     f"{body_list_step}/output.json")

    # Pipelines live at <repo_root>/pipelines/<name>/, so repo_root is two levels up
    src_path = repo_root / "src"

    env = step_environment(pipeline_dir, src_path)
    if "DATABASE_URL" in os.environ and "DATABASE_URL" not in env:
        print("Ignoring the remote DATABASE_URL: pipeline runs use local.db")

    prev_out = None

    for index, step_name in enumerate(steps):
        if index > end_index:
            break

        # Resolve output path first — needed for both skip and execution paths
        if step_name.startswith("/"):
            step_out = repo_root / step_name.lstrip("/") / "output.json"
        else:
            step_out = pipeline_dir / "steps" / step_name / "output.json"

        if index < start_index:
            print(f"Skipping {step_name} (before --from {args.from_step})")
            prev_out = step_out
            continue

        # Absolute-path step: validate upstream output, set prev_out, no subprocess
        if step_name.startswith("/"):
            if not step_out.exists() or step_out.stat().st_size == 0:
                parts = Path(step_name).parts
                pipeline_name = parts[2] if len(parts) >= 3 else step_name
                sys.exit(
                    f"upstream step {step_name} has no output — run {pipeline_name} first"
                )
            print(f"Using upstream output from {step_name}")
            prev_out = step_out
            continue

        step_dir = pipeline_dir / "steps" / step_name
        input_step = input_steps.get(step_name)
        if input_step is None:
            input_out = prev_out
        elif input_step.startswith("/"):
            input_out = repo_root / input_step.lstrip("/") / "output.json"
        else:
            input_out = pipeline_dir / "steps" / input_step / "output.json"
        is_from_step = args.from_step is not None and step_name == args.from_step
        if (not args.force and not is_from_step and step_name not in always_run
                and not is_stale(step_out, input_out)):
            print(f"Skipping {step_name} (up to date)")
            prev_out = step_out
            continue

        cmd = [
            sys.executable,
            str(step_dir / "process.py"),
            "--input", str(input_out) if input_out is not None else str(step_dir),
            "--output", str(step_out),
        ]
        if args.force:
            cmd.append("--force")
        if args.verbose:
            cmd.append("--verbose")
        if args.public_body is not None:
            cmd += ["--public-body", str(args.public_body)]
        if args.doc is not None:
            cmd += ["--doc", args.doc]

        result = subprocess.run(cmd, env=env)

        if result.returncode != 0:
            print(f"Step {step_name} failed with exit code {result.returncode}", file=sys.stderr)
            if args.stop_on_error:
                sys.exit(result.returncode)

        prev_out = step_out


if __name__ == "__main__":
    main()
