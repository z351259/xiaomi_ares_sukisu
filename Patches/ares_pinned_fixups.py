#!/usr/bin/env python3
"""Idempotent ares 4.14 compatibility fixups for the pinned July 2026 SUSFS patch set.

Runs in the GitHub Actions workspace after the generic + supplemental SUSFS patches.
Usage: python3 ares_pinned_fixups.py kernel
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("kernel")

# 1) mm/memory.c: the pinned generic patch may add SUSFS_IS_INODE_SUS_MAP() usage
#    while its include hunk is rejected. Ensure susfs_def.h is included.
p = root / "mm/memory.c"
s = p.read_text()
if "#include <linux/susfs_def.h>" not in s:
    m = re.search(r"^#include <asm/pgtable\.h>\r?\n", s, re.M)
    assert m, "mm/memory.c: asm/pgtable.h include anchor not found"
    block = "\n#ifdef CONFIG_KSU_SUSFS_SUS_MAP\n#include <linux/susfs_def.h>\n#endif\n"
    s = s[:m.end()] + block + s[m.end():]
    p.write_text(s)
    print("fixed mm/memory.c: added susfs_def.h include")
else:
    print("mm/memory.c: susfs_def.h include already present")

# 2) fs/proc/base.c: modernize the supplemental mem_rw SUS_MAP block.
p = root / "fs/proc/base.c"
s = p.read_text()
legacy_base = re.compile(
    r"#ifdef CONFIG_KSU_SUSFS_SUS_MAP\s*"
    r"vma = find_vma\(mm, addr\);\s*"
    r"if \(vma && vma->vm_file\) \{\s*"
    r"struct inode \*inode = file_inode\(vma->vm_file\);\s*"
    r"if \(unlikely\(inode->i_mapping->flags & BIT_SUS_MAPS\) && susfs_is_current_proc_umounted\(\)\) \{"
)
modern_base = (
    "#ifdef CONFIG_KSU_SUSFS_SUS_MAP\n"
    "\t\t{\n"
    "\t\t\tstruct vm_area_struct *vma = find_vma(mm, addr);\n"
    "\t\t\tif (vma && vma->vm_file &&\n"
    "\t\t\t    SUSFS_IS_INODE_SUS_MAP(file_inode(vma->vm_file))) {"
)
s, n = legacy_base.subn(modern_base, s)
if n:
    assert n == 1, f"fs/proc/base.c: expected one legacy mem_rw block, fixed {n}"
    assert "BIT_SUS_MAPS" not in s
    p.write_text(s)
    print("fixed fs/proc/base.c: declared local vma and switched to SUSFS_IS_INODE_SUS_MAP")
elif "BIT_SUS_MAPS" in s:
    raise SystemExit("fs/proc/base.c: legacy mem_rw block found but not matched")
else:
    print("fs/proc/base.c: no legacy SUS_MAP mem_rw block present")

# 3) fs/proc/task_mmu.c: restore externs rejected by the generic patch when absent,
#    and modernize the two SUS_MAP checks from the supplemental taskmmu patch.
p = root / "fs/proc/task_mmu.c"
s = p.read_text()
marker = "static void\nshow_map_vma(struct seq_file *m, struct vm_area_struct *vma)\n{"
if "extern void susfs_sus_kstat_spoof_show_map_vma" not in s:
    assert s.count(marker) == 1, f"task_mmu show_map_vma marker count {s.count(marker)}"
    decls = (
        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n"
        "extern void susfs_sus_kstat_spoof_show_map_vma(struct inode *inode, dev_t *out_dev, unsigned long *out_ino);\n"
        "#endif\n"
        "#ifdef CONFIG_KSU_SUSFS_OPEN_REDIRECT\n"
        "extern int susfs_open_redirect_spoof_show_map_vma(struct inode *inode, unsigned long *out_ino, dev_t *out_dev, char *spoofed_name);\n"
        "#endif\n\n"
    )
    s = s.replace(marker, decls + marker, 1)
    print("fixed fs/proc/task_mmu.c: inserted missing spoof extern declarations")
else:
    print("fs/proc/task_mmu.c: spoof extern declarations already present")

legacy_mmu = re.compile(
    r"if \(inode->i_mapping &&\s+"
    r"unlikely\(test_bit\(AS_FLAGS_SUS_MAP, &inode->i_mapping->flags\) &&\s+"
    r"susfs_is_current_proc_umounted_app\(\)\)\)\s+\{"
)
s, n = legacy_mmu.subn("\t\tif (SUSFS_IS_INODE_SUS_MAP(inode))\n\t\t{", s)
if n:
    assert n == 2, f"fs/proc/task_mmu.c: expected two legacy SUS_MAP checks, fixed {n}"
    p.write_text(s)
    print("fixed fs/proc/task_mmu.c: modernized 2 SUS_MAP checks")
elif "AS_FLAGS_SUS_MAP" in s and "i_mapping->flags" in s:
    raise SystemExit("fs/proc/task_mmu.c: legacy SUS_MAP check found but not matched")
else:
    p.write_text(s)
    print("fs/proc/task_mmu.c: SUS_MAP checks already modern")

assert "#include <linux/susfs_def.h>" in (root / "mm/memory.c").read_text()
print("ares compatibility fixups complete")
