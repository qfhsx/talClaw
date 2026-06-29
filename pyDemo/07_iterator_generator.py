#!/usr/bin/env python3
"""
Demo 7: 迭代器与生成器
"""


class Countdown:
    """自定义迭代器，实现从指定数值递减到 1 的倒计时。"""

    def __init__(self, start):
        """初始化倒计时迭代器。

        Args:
            start (int): 倒计时起始值（必须为正整数）。
        """
        self.start = start

    def __iter__(self):
        """返回迭代器对象自身。

        Returns:
            Countdown: 迭代器实例。
        """
        return self

    def __next__(self):
        """返回下一个倒计时数值。

        Returns:
            int: 当前倒计时数值。

        Raises:
            StopIteration: 当倒计时结束时抛出。
        """
        if self.start <= 0:
            raise StopIteration
        self.start -= 1
        return self.start + 1


# 生成器函数
def fibonacci(n):
    """生成斐波那契数列的前 n 项。

    Args:
        n (int): 需要生成的项数。

    Yields:
        int: 斐波那契数列的每一项。
    """
    a, b = 0, 1
    count = 0
    while count < n:
        yield a
        a, b = b, a + b
        count += 1


def main():
    """运行迭代器与生成器演示。

    演示内容包括：
    - 自定义迭代器类（__iter__ / __next__）
    - 生成器函数（yield）
    - 生成器表达式
    - yield from 递归扁平化
    """
    print("=" * 40)
    print("Demo 7: Iterator & Generator")
    print("=" * 40)

    print("\n--- 自定义迭代器 ---")
    print("Countdown from 5:")
    for num in Countdown(5):
        print(f"  {num}")

    print("\n--- 生成器函数 ---")
    print("Fibonacci (前10个):")
    for i, fib in enumerate(fibonacci(10)):
        print(f"  F({i}) = {fib}")

    print("\n--- 生成器表达式 ---")
    squares = (x**2 for x in range(1, 6))
    print(f"Squares: {list(squares)}")

    print("\n--- yield from ---")
    def flatten(nested):
        """递归扁平化嵌套列表。

        Args:
            nested (list): 可能包含嵌套列表的列表。

        Yields:
            Any: 扁平化后的每一个非列表元素。
        """
        for item in nested:
            if isinstance(item, list):
                yield from flatten(item)
            else:
                yield item

    nested = [1, [2, [3, 4]], 5]
    print(f"Flatten {nested}: {list(flatten(nested))}")


if __name__ == "__main__":
    main()
