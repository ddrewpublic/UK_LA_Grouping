"""
custom_logger.py

Rich + file-based logging setup utility for CLI-based data processing workflows.

Supports config-driven base paths and multiple output files.

Author: Daniel Drew
"""

import logging
import sys
from rich.logging import RichHandler
from rich.console import Console
from pathlib import Path
from typing import Optional


# --- add near other logging helpers in custom_logger.py ---
class AlignedFileFormatter(logging.Formatter):
    """
    File formatter that:
      - puts source (pathname:lineno) on the first line only, aligned to a fixed column
      - indents continuation lines with a single leading TAB
    """

    def __init__(self, *, datefmt: str = "%Y-%m-%d %H:%M:%S", message_col: int = 32, source_col: int = 220):
        super().__init__(datefmt=datefmt)
        self.message_col: int = message_col  # where the *message* should start
        self.source_col: int = source_col  # where the source should start (first line only)

    def format(self, record: logging.LogRecord) -> str:
        ts = self.formatTime(record, self.datefmt)
        lvl = record.levelname
        src = f"{record.filename}:{record.lineno}"

        # prefix up to (but not including) the message
        prefix = f"{ts} [{lvl}] "
        # compute padding so message starts at message_col
        pad_to_msg = max(1, self.message_col - len(prefix))
        msg_lines = (record.getMessage() or "").splitlines() or [""]

        # first line left part (prefix + spaces + first msg line)
        left_first = f"{prefix}{' ' * pad_to_msg}{msg_lines[0]}"

        # add spacing so source begins at source_col (at least 1 space gap)
        pad_to_src = max(1, self.source_col - len(left_first) - len(src))
        first_line = f"{left_first}{' ' * pad_to_src}{src}"

        # continuation lines: start exactly at message_col with 4 spaces before text if you prefer
        cont_prefix = " " * self.message_col
        cont_lines = [f"{cont_prefix}{line}" for line in msg_lines[1:]]

        return "\n".join([first_line] + cont_lines)


def setup_logger(log_file: Optional[Path] = None,
                 error_log_file: Optional[Path] = None,
                 level: str = "INFO",
                 overwrite: bool = True,
                 width: int = 220) -> logging.Logger:
    """
    Configure a logger with rich formatting, full file output, and error-specific file.

    Args:
        log_file (Optional[Path]): File path for general logs.
        error_log_file (Optional[Path]): File path for ERROR+ logs.
        level (str): Logging level threshold (e.g., 'DEBUG', 'INFO').
        overwrite (bool): Flag to overwrite append or file if exists.
        width (int): Width of each log line.

    Returns:
        logging.Logger: Configured logger instance.
    """
    logger = logging.getLogger("config_loader_logger")
    if logger.hasHandlers():
        logger.handlers.clear()
    logger.setLevel(level.upper())

    # ---- Console handler with Rich formatting ----
    rich_handler = RichHandler(
        console=Console(file=sys.stdout),  # stdout as before
        rich_tracebacks=True,
        show_time=True,  # show time on the left column
        show_level=True,  # show [LEVEL]
        show_path=True,  # file:line on the right column
        log_time_format="%Y-%m-%d %H:%M:%S",  # ==> "2025-10-10 12:40:42"
        omit_repeated_times=False,  # <— add t
    )
    logger.addHandler(rich_handler)

    # Standard formatter for files (keeps existing format)
    # file_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s %(pathname)s:%(lineno)d", "%Y-%m-%d %H:%M:%S")
    file_fmt = AlignedFileFormatter(datefmt="%Y-%m-%d %H:%M:%S", message_col=32, source_col=width)

    if log_file:
        log_file = Path(log_file).resolve()
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file,
                                           mode=("w" if overwrite else "a"),
                                           encoding="utf-8")
        file_handler.setLevel(level.upper())
        file_handler.setFormatter(file_fmt)
        # file_handler.addFilter(IndentMultilineFilterTabs())
        logger.addHandler(file_handler)

    if error_log_file:
        error_log_file = Path(error_log_file).resolve()
        if not log_file or error_log_file != Path(error_log_file).resolve():
            error_log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(error_log_file,
                                               mode=("w" if overwrite else "a"),
                                               encoding="utf-8")
            file_handler.setLevel(logging.ERROR)
            file_handler.setFormatter(file_fmt)
            # file_handler.addFilter(IndentMultilineFilterTabs())
            logger.addHandler(file_handler)

    logger.propagate = False
    return logger


def main():
    return True


if __name__ == "__main__":
    main()
