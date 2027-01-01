"""Looks at a boundary in a process of its own, for so long and no longer.

Anyone can write a boundary, and a scribble of a thousand lines that all cross takes hours to make into an area, though its file
is a few kilobytes. No error is raised meanwhile, so nothing but a clock ends it."""
import multiprocessing
import multiprocessing.connection
import threading

from . import outline

#: How long one may take. The slowest real one takes under a second.
SECONDS = 20
#: Late once may be a computer that slept meanwhile. Late twice is the boundary.
TRIES = 2


def answer(pipe: multiprocessing.connection.Connection) -> None:
    """The other process: for each boundary it is given, why it is no area, or nothing where it is one."""
    while True:
        try:
            text = pipe.recv()
        except EOFError:
            return
        try:
            outline.area_in(text)
            pipe.send(("", None))
        except outline.Unusable as why:
            pipe.send((str(why), None))
        except Exception as error:
            pipe.send((None, type(error).__name__))


class Broken(Exception):
    """The boundary could not be looked at, and that is not known to be its fault."""


class Looker:
    """One other process, started when it is first asked, and again after one was ended."""

    def __init__(self, seconds: float = SECONDS) -> None:
        self.seconds, self.turn = seconds, threading.Lock()
        self.process: multiprocessing.process.BaseProcess | None = None
        self.pipe: multiprocessing.connection.Connection | None = None

    def start(self) -> None:
        # A fresh one and no copy of this, which has threads.
        fresh = multiprocessing.get_context("spawn")
        ours, theirs = fresh.Pipe()
        process = fresh.Process(target=answer, args=(theirs,), daemon=True)
        try:
            process.start()
        except Exception:
            ours.close()
            raise
        finally:
            theirs.close()
        self.process, self.pipe = process, ours
        # Its first answer waits for its libraries too, which is not counted against a boundary.
        self.pipe.send("")
        if not self.pipe.poll(120):
            self.end()
            raise Broken("the other process did not start")
        self.pipe.recv()

    def end(self) -> None:
        if self.process is not None and self.pipe is not None:
            self.process.kill()
            self.process.join()
            self.pipe.close()
        self.process = self.pipe = None

    def why(self, text: str) -> str:
        """Why a boundary is no area that can be worked with, or nothing where it is one."""
        with self.turn:
            late = 0
            for _ in range(TRIES):
                if self.pipe is None:
                    self.start()
                try:
                    self.pipe.send(text)
                    if self.pipe.poll(self.seconds):
                        why, broke = self.pipe.recv()
                        if broke is not None:
                            raise Broken(broke)
                        return why
                    late += 1
                except (EOFError, OSError):
                    # It fell over, which may be the computer's doing and not the boundary's.
                    pass
                self.end()
            if late < TRIES:
                raise Broken("the other process fell over")
            return "takes too long to work out"
