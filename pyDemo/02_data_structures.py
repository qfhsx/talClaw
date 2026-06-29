#!/usr/bin/env python3
"""
Demo 2: 数据结构 - List, Dict, Set, Tuple
"""

def main():
    """运行数据结构演示。

    演示内容包括：
    - List 列表的增删改查与切片
    - 列表推导式
    - Dict 字典的 CRUD 与遍历
    - Set 集合的交并差运算
    - Tuple 元组的定义与解包
    """
    print("=" * 40)
    print("Demo 2: Data Structures")
    print("=" * 40)

    # List 列表
    print("\n--- List ---")
    fruits = ["apple", "banana", "cherry"]
    print(f"Fruits: {fruits}")
    fruits.append("orange")
    print(f"After append: {fruits}")
    print(f"First fruit: {fruits[0]}")
    print(f"Slice [1:3]: {fruits[1:3]}")

    # List Comprehension
    squares = [x**2 for x in range(1, 6)]
    print(f"Squares: {squares}")

    # Dict 字典
    print("\n--- Dict ---")
    person = {"name": "Bob", "age": 30, "city": "Beijing"}
    print(f"Person: {person}")
    print(f"Name: {person['name']}")
    person["job"] = "Engineer"
    print(f"After update: {person}")
    for key, value in person.items():
        print(f"  {key}: {value}")

    # Set 集合
    print("\n--- Set ---")
    a = {1, 2, 3, 4}
    b = {3, 4, 5, 6}
    print(f"Set A: {a}")
    print(f"Set B: {b}")
    print(f"Intersection: {a & b}")
    print(f"Union: {a | b}")
    print(f"Difference: {a - b}")

    # Tuple 元组
    print("\n--- Tuple ---")
    point = (10, 20)
    print(f"Point: {point}")
    x, y = point
    print(f"Unpacked: x={x}, y={y}")


if __name__ == "__main__":
    main()
