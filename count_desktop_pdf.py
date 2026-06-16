# -*- coding: utf-8 -*-
"""
统计 Windows 桌面上 .pdf 文件的数量。
"""

import os
import glob


def count_pdf_on_desktop():
    """统计桌面上的 .pdf 文件数量"""
    # 获取当前用户的桌面路径
    desktop = os.path.join(os.environ['USERPROFILE'], 'Desktop')

    if not os.path.exists(desktop):
        print(f"桌面路径不存在: {desktop}")
        return

    # 使用 glob 匹配所有 .pdf 文件（不区分大小写）
    pdf_files = glob.glob(os.path.join(desktop, '*.pdf'))
    pdf_files += glob.glob(os.path.join(desktop, '*.PDF'))

    # 去重（如果有同名不同大小写的文件）
    pdf_files = list(set(pdf_files))

    print(f"桌面路径: {desktop}")
    print(f"PDF 文件数量: {len(pdf_files)}")

    if pdf_files:
        print("\n文件列表:")
        for f in sorted(pdf_files):
            print(f"  {os.path.basename(f)}")


if __name__ == '__main__':
    count_pdf_on_desktop()
