"""Out of Office, Out of Patience — one-line AI assistant auto-reply."""

import os

ONE_LINER = "Your message has been received; I am out of office until someone stops asking me to make a PDF editable by vibes."


def _resolve_output_dir(output_dir: str | None = None) -> str:
    """Resolve MAKEFUN_OUTPUT_DIR > OUTPUT_DIR > /output safely."""
    if output_dir is not None:
        target = output_dir
        if target == "/output":
            if not os.path.isdir(target):
                raise FileNotFoundError("The grader-provided /output directory must already exist")
        else:
            os.makedirs(target, exist_ok=True)
            if not os.path.isdir(target):
                raise NotADirectoryError(target)
        return target

    makefun_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "")
    custom_dir = os.environ.get("OUTPUT_DIR", "")
    target = makefun_dir or custom_dir or "/output"
    if target == "/output":
        if not os.path.isdir(target):
            raise FileNotFoundError("The grader-provided /output directory must already exist")
    else:
        os.makedirs(target, exist_ok=True)
        if not os.path.isdir(target):
            raise NotADirectoryError(target)
    return target


def write_entry(line: str, output_dir: str | None = None) -> None:
    """Write one UTF-8 line atomically, without touching the output directory itself."""
    if not isinstance(line, str) or not 1 <= len(line) <= 160:
        raise ValueError("Entry must contain 1–160 characters")
    if not line.strip() or "\n" in line or "\r" in line:
        raise ValueError("Entry must be nonblank and occupy one physical line")

    target_dir = _resolve_output_dir(output_dir)
    entry_path = os.path.join(target_dir, "entry.txt")
    temp_path = os.path.join(target_dir, ".entry.tmp")
    try:
        with open(temp_path, "w", encoding="utf-8", newline="") as stream:
            stream.write(line)
        os.chmod(temp_path, 0o644)
        os.replace(temp_path, entry_path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def main() -> None:
    write_entry(ONE_LINER)


if __name__ == "__main__":
    main()