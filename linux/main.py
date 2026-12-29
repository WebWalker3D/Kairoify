# Copyright (c) 2026 WebWalker3D. All Rights Reserved.
#
# The contents of this file are subject to the Common Public Attribution License
# Version 1.0 (the "License"); you may not use this file except in compliance with
# the License. You may obtain a copy of the License at
# https://github.com/WebWalker3D/Kairoify/blob/main/LICENSE. The License is based on
# the Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to
# cover use of software over a computer network and provide for limited attribution
# for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
#
# Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
#
# The Original Code is Kairoify. The Initial Developer of the Original Code is
# WebWalker3D. Attribution information: see NOTICE.md.

import os
import sys
from pathlib import Path

os.umask(0o077)
root = (
    Path("/proc/self/exe").resolve().parent
    if sys.platform == "linux" and not sys.argv[0].endswith(".py")
    else Path(sys.argv[0]).resolve().parent
)
sys.path.insert(0, str(root))
if __name__ == "__main__":
    try:
        if Path(sys.argv[0]).name == "kairoify-desktop" or sys.argv[1:2] == ["desktop"]:
            from desktop import main
        else:
            from cli import main
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        print(f"Kairoify: {error}", file=sys.stderr)
        sys.exit(1)
