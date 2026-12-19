#!/usr/bin/env python3
"""Fires When It Should: save a new description into one of the user's own skills, after their yes.

Usage:
  python3 rewrite.py SKILL.md "New description" --backup DIR
  python3 rewrite.py SKILL.md --restore DIR

Copies the SKILL.md into DIR first, then replaces only the description line in
its frontmatter; the rest of the file is kept as it was. --restore puts the
backup back. Refuses a description over 1,024 characters.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def backup_name(path):
    """One backup per skill file, named by its path, so two skills with the same name can't collide."""
    real = os.path.realpath(path)
    return "%s-%s.SKILL.md" % (common.read_skill(path)["name"],
                               common.hashlib.sha256(real.encode("utf-8")).hexdigest()[:10])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) == 3 and argv[1] == "--restore":
        path, folder = argv[0], argv[2]
        src = os.path.join(folder, backup_name(path))
        if not os.path.exists(src):
            print("no backup at %s" % src)
            return 2
        shutil.copy2(src, path)
        print("Restored %s" % path)
        return 0
    if len(argv) != 4 or argv[2] != "--backup":
        print(__doc__.strip())
        return 2
    path, new, folder = argv[0], argv[1], argv[3]
    if len(new) > 1024:
        print("The new description is %d characters; keep it under 1,024." % len(new))
        return 2
    if not common.read_skill(path):
        print("can't read %s" % path)
        return 2
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, backup_name(path))
    if not os.path.exists(dest):
        shutil.copy2(path, dest)
    before = common.read_skill(path)["description"]
    common.set_description(path, new)
    after = common.read_skill(path)["description"]
    print(common.json.dumps({"skill": common.read_skill(path)["name"], "before": before, "after": after,
                             "backup": dest}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
