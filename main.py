import sys

from doctor import winutil
from doctor.ui import main

if __name__ == "__main__":
    # Services and odoo.conf (in Program Files) need admin rights
    if not winutil.is_admin():
        winutil.relaunch_as_admin()
        sys.exit()
    main()
