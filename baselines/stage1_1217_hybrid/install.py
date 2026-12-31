"""Install the course SimObject into the isolated v25.1.0.1 checkout."""
from pathlib import Path
import shutil
import sys

folder = Path(__file__).resolve().parent
source = Path(sys.argv[1]).resolve() / "src/mem/cache/prefetch"
sconscript = source / "SConscript"
text = sconscript.read_text()
for file in ("CourseHybrid.py", "course_hybrid.cc", "course_hybrid.hh"):
    shutil.copyfile(folder / file, source / file)
setup = "\nSimObject('CourseHybrid.py', sim_objects=['CourseHybridPrefetcher'])\nSource('course_hybrid.cc')\n"
if "Source('course_hybrid.cc')" not in text:
    sconscript.write_text(text + setup)
