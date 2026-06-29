#!/usr/bin/env python3
"""
Demo 1: 基础语法 - Hello World 与变量
"""

def main():
    """运行 Hello World 与变量类型演示。

    演示内容包括：
    - 基础 print 输出
    - 变量定义与类型展示
    - 多种字符串格式化方式（f-string、format、%）
    """
    print("=" * 40)
    print("Demo 1: Hello World & Variables")
    print("=" * 40)

    # 基础输出
    print("Hello, World!")

    # 变量与类型
    name = "Alice"
    age = 25
    height = 1.68
    is_student = True

    print(f"\nName: {name} (type: {type(name).__name__})")
    print(f"Age: {age} (type: {type(age).__name__})")
    print(f"Height: {height} (type: {type(height).__name__})")
    print(f"Is Student: {is_student} (type: {type(is_student).__name__})")

    # 字符串格式化
    print(f"\n--- 字符串格式化 ---")
    print(f"My name is {name}, I'm {age} years old.")
    print("My name is {}, I'm {} years old.".format(name, age))
    print("PI = {:.2f}".format(3.1415926))


if __name__ == "__main__":
    main()
