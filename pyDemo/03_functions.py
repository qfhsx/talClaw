#!/usr/bin/env python3
"""
Demo 3: 函数 - 定义、参数、返回值
"""


# 基础函数
def greet(name, greeting="Hello"):
    """返回问候语。

    Args:
        name (str): 被问候者的名字。
        greeting (str, optional): 问候词，默认为 "Hello"。

    Returns:
        str: 格式化后的问候语。
    """
    return f"{greeting}, {name}!"


# 可变参数
def sum_all(*numbers):
    """计算所有传入数字的总和。

    Args:
        *numbers (int | float): 任意数量的数值参数。

    Returns:
        int | float: 所有数字的总和。
    """
    return sum(numbers)


# 关键字参数
def print_info(**kwargs):
    """打印所有传入的关键字参数。

    Args:
        **kwargs: 任意数量的键值对参数。
    """
    for key, value in kwargs.items():
        print(f"  {key}: {value}")


# Lambda 表达式
square = lambda x: x ** 2
"""计算一个数的平方。

Args:
    x (int | float): 待平方的数值。

Returns:
    int | float: 平方结果。
"""


# 装饰器
def timer(func):
    """计时装饰器，打印被装饰函数的执行耗时。

    Args:
        func (callable): 被装饰的函数。

    Returns:
        callable: 包装后的函数。
    """
    import time

    def wrapper(*args, **kwargs):
        """包装函数，负责计时并调用原函数。"""
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        print(f"  ⏱ {func.__name__} took {elapsed:.4f}s")
        return result

    return wrapper


@timer
def slow_function(n):
    """模拟一个耗时计算（累加 0 到 n-1）。

    Args:
        n (int): 累加的上限（不包含）。

    Returns:
        int: 累加结果。
    """
    total = 0
    for i in range(n):
        total += i
    return total


def main():
    """运行函数特性演示。

    演示内容包括：
    - 基础函数与默认参数
    - 可变参数 (*args)
    - 关键字参数 (**kwargs)
    - Lambda 表达式与排序
    - 装饰器计时
    """
    print("=" * 40)
    print("Demo 3: Functions")
    print("=" * 40)

    print("\n--- 基础函数 ---")
    print(greet("World"))
    print(greet("Python", "Hi"))

    print("\n--- 可变参数 ---")
    print(f"sum_all(1, 2, 3, 4, 5) = {sum_all(1, 2, 3, 4, 5)}")

    print("\n--- 关键字参数 ---")
    print_info(name="Alice", age=25, city="Beijing")

    print("\n--- Lambda ---")
    print(f"square(5) = {square(5)}")
    numbers = [1, 5, 3, 9, 2]
    print(f"sorted by square: {sorted(numbers, key=square)}")

    print("\n--- 装饰器 ---")
    result = slow_function(1000000)
    print(f"  Result: {result}")


if __name__ == "__main__":
    main()
