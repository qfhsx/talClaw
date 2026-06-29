#!/usr/bin/env python3
"""
Demo 5: 文件读写 - txt, json, csv
"""
import json
import csv
import os


def main():
    """运行文件读写演示。

    演示内容包括：
    - 文本文件 (.txt) 的写入与读取
    - JSON 文件 (.json) 的序列化与反序列化
    - CSV 文件 (.csv) 的写入与 DictReader 读取

    输出文件保存在 pyDemo/output/ 目录下。
    """
    print("=" * 40)
    print("Demo 5: File I/O")
    print("=" * 40)

    demo_dir = "pyDemo/output"
    os.makedirs(demo_dir, exist_ok=True)

    # 文本文件
    print("\n--- 文本文件 ---")
    txt_path = os.path.join(demo_dir, "demo.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("Hello, Python!\n")
        f.write("第二行内容\n")

    with open(txt_path, "r", encoding="utf-8") as f:
        content = f.read()
    print(f"读取内容:\n{content}")

    # JSON 文件
    print("\n--- JSON 文件 ---")
    json_path = os.path.join(demo_dir, "demo.json")
    data = {
        "name": "Alice",
        "age": 25,
        "skills": ["Python", "JavaScript", "Go"],
        "address": {"city": "Beijing", "zip": "100000"}
    }

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    with open(json_path, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    print(f"读取 JSON:\n{json.dumps(loaded, ensure_ascii=False, indent=2)}")

    # CSV 文件
    print("\n--- CSV 文件 ---")
    csv_path = os.path.join(demo_dir, "demo.csv")
    rows = [
        ["Name", "Age", "City"],
        ["Alice", "25", "Beijing"],
        ["Bob", "30", "Shanghai"],
        ["Charlie", "35", "Shenzhen"],
    ]

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            print(f"  {row}")

    print(f"\n✅ 所有文件已保存到 {demo_dir}/")


if __name__ == "__main__":
    main()
