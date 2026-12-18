"""Compile a copy of the Pacman game and run its JUnit tests.

The original project is never modified. Each check copies the sources, applies
at most one local edit, then records which test methods passed.
"""

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

PLAY_ROOT = Path(tempfile.gettempdir()) / "poser-pacman-play"
_game_process: subprocess.Popen | None = None

JAVA_HOME = os.environ.get(
    "JAVA_HOME",
    "/Library/Java/JavaVirtualMachines/jdk-22.jdk/Contents/Home",
)
DEFAULT_PACMAN_ROOT = Path(
    os.environ.get("POSER_PACMAN_ROOT", "/Users/riyapawar/Documents/GitHub/pacman")
)
VENDOR = Path(__file__).resolve().parents[2] / "vendor"

MOVEMENT_CLASSES = [
    "edu.unl.raikes.pacman.test.PacmanTest",
    "edu.unl.raikes.pacman.test.GameBoardTest",
    "edu.unl.raikes.pacman.test.GhostTest",
]
PATHFINDER_CLASSES = ["edu.unl.raikes.pacman.test.PathFinderTest"]

_LISTENER = r"""
import org.junit.runner.Description;
import org.junit.runner.JUnitCore;
import org.junit.runner.Result;
import org.junit.runner.notification.Failure;
import org.junit.runner.notification.RunListener;

public class PoserJUnitMain {
    public static void main(String[] args) throws Exception {
        JUnitCore core = new JUnitCore();
        core.addListener(new RunListener() {
            public void testFailure(Failure failure) {
                Description description = failure.getDescription();
                System.out.println("POSER_FAIL " + description.getClassName() + "." + description.getMethodName());
            }

            public void testFinished(Description description) {
                System.out.println("POSER_DONE " + description.getClassName() + "." + description.getMethodName());
            }
        });
        Class<?>[] classes = new Class<?>[args.length];
        for (int i = 0; i < args.length; i++) {
            classes[i] = Class.forName(args[i]);
        }
        Result result = core.run(classes);
        System.out.println("POSER_TOTAL " + result.getRunCount() + " " + result.getFailureCount());
    }
}
"""

_FREEZE_ROTATION = "this.image = Sprite.rotateImg(this.image, 90 * directionDifference);"


@dataclass
class OracleResult:
    compiled: bool
    tests: dict[str, bool] = field(default_factory=dict)
    compile_log: str = ""
    run_log: str = ""
    mutation: str | None = None
    play_root: Path | None = None

    @property
    def failures(self) -> list[str]:
        if not self.compiled:
            return ["compile"]
        return sorted(name for name, passed in self.tests.items() if not passed)

    @property
    def passed(self) -> bool:
        return self.compiled and not self.failures


def _java_tools() -> tuple[str, str]:
    home = Path(JAVA_HOME)
    javac = home / "bin" / "javac"
    java = home / "bin" / "java"
    if not javac.exists() or not java.exists():
        raise FileNotFoundError(
            f"JDK not found at {home}. Set JAVA_HOME to a JDK that can compile the Pacman project."
        )
    return str(javac), str(java)


def _apply_mutation(root: Path, mutation: str | None) -> None:
    if mutation is None:
        return
    if mutation != "freeze_rotation":
        raise ValueError(f"unknown mutation {mutation}")
    target = root / "src" / "edu" / "unl" / "raikes" / "pacman" / "PacMan.java"
    source = target.read_text()
    if _FREEZE_ROTATION not in source:
        raise RuntimeError("could not find the rotation line to edit")
    target.write_text(source.replace(_FREEZE_ROTATION, "// rotation removed by the requested edit", 1))


def _prepare_copy(pacman_root: Path, root: Path, mutation: str | None) -> None:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    shutil.copytree(pacman_root / "src", root / "src")
    if (pacman_root / "images").exists():
        shutil.copytree(pacman_root / "images", root / "images")
    board = pacman_root / "board.txt"
    if board.exists():
        shutil.copy(board, root / "board.txt")
    _apply_mutation(root, mutation)


def _compile_and_test(root: Path, classes: list[str], classpath: str, javac: str, java: str, mutation: str | None) -> OracleResult:
    classes_dir = root / "classes"
    classes_dir.mkdir()
    sources = [str(path) for path in (root / "src").rglob("*.java")]
    listener = root / "PoserJUnitMain.java"
    listener.write_text(_LISTENER)
    compiled = subprocess.run(
        [javac, "-encoding", "UTF-8", "-cp", classpath, "-d", str(classes_dir), *sources, str(listener)],
        capture_output=True,
        text=True,
    )
    if compiled.returncode != 0:
        return OracleResult(
            compiled=False,
            compile_log=(compiled.stdout + compiled.stderr).strip(),
            mutation=mutation,
            play_root=root,
        )

    run_cp = os.pathsep.join([str(classes_dir), classpath])
    ran = subprocess.run(
        [java, "-cp", run_cp, "PoserJUnitMain", *classes],
        capture_output=True,
        text=True,
        cwd=root,
    )
    log = (ran.stdout + "\n" + ran.stderr).strip()
    done: set[str] = set()
    failed: set[str] = set()
    for line in log.splitlines():
        if line.startswith("POSER_DONE "):
            done.add(line.removeprefix("POSER_DONE ").strip())
        elif line.startswith("POSER_FAIL "):
            failed.add(line.removeprefix("POSER_FAIL ").strip())
    tests = {name: name not in failed for name in done}
    return OracleResult(compiled=True, tests=tests, run_log=log, mutation=mutation, play_root=root)


def launch_game(play_root: Path) -> bool:
    """Open the Swing Pacman window for this copy. A previous window is closed first."""
    global _game_process
    if _game_process is not None and _game_process.poll() is None:
        _game_process.terminate()
    _, java = _java_tools()
    classes_dir = play_root / "classes"
    javafx = DEFAULT_PACMAN_ROOT / "JavaFX_OSX_jars" / "javafx.base.jar"
    classpath = os.pathsep.join([str(classes_dir), str(javafx)])
    env = os.environ.copy()
    env["JAVA_HOME"] = JAVA_HOME
    _game_process = subprocess.Popen(
        [java, "-Djava.awt.headless=false", "-cp", classpath, "edu.unl.raikes.pacman.GameRunner"],
        cwd=play_root,
        start_new_session=True,
        env=env,
    )
    time.sleep(0.8)
    return _game_process.poll() is None


def run_oracle(
    classes: list[str],
    mutation: str | None = None,
    pacman_root: Path | None = None,
    keep: bool = False,
) -> OracleResult:
    pacman_root = Path(pacman_root or DEFAULT_PACMAN_ROOT)
    if not pacman_root.exists():
        raise FileNotFoundError(f"Pacman project not found at {pacman_root}")

    javac, java = _java_tools()
    javafx = pacman_root / "JavaFX_OSX_jars" / "javafx.base.jar"
    junit = VENDOR / "junit-4.13.2.jar"
    hamcrest = VENDOR / "hamcrest-core-1.3.jar"
    for jar in (javafx, junit, hamcrest):
        if not jar.exists():
            raise FileNotFoundError(f"missing {jar}")
    classpath = os.pathsep.join([str(junit), str(hamcrest), str(javafx)])

    if keep:
        root = PLAY_ROOT
        _prepare_copy(pacman_root, root, mutation)
        return _compile_and_test(root, classes, classpath, javac, java, mutation)

    with tempfile.TemporaryDirectory(prefix="poser-pacman-") as tmp:
        root = Path(tmp) / "game"
        _prepare_copy(pacman_root, root, mutation)
        result = _compile_and_test(root, classes, classpath, javac, java, mutation)
        result.play_root = None
        return result
