#!/usr/bin/env python3
"""
Demo 10: 装饰器模式 - 实用装饰器合集
"""
import functools
import time


def retry(max_attempts=3, delay=1):
    """返回一个重试装饰器，在函数失败时自动重试。

    Args:
        max_attempts (int, optional): 最大重试次数，默认为 3。
        delay (float, optional): 每次重试之间的延迟（秒），默认为 1。

    Returns:
        callable: 装饰器函数。
    """
    def decorator(func):
        """实际的装饰器函数。

        Args:
            func (callable): 被装饰的原始函数。

        Returns:
            callable: 包装后的函数。
        """
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            """包装函数，负责重试逻辑。"""
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    print(f"  ⚠️ 尝试 {attempt}/{max_attempts} 失败: {e}")
                    if attempt < max_attempts:
                        time.sleep(delay)
            raise Exception(f"{max_attempts} 次尝试后仍然失败")
        return wrapper
    return decorator


def cache_result(func):
    """简单缓存装饰器，使用字典缓存函数结果。

    Args:
        func (callable): 被装饰的函数。

    Returns:
        callable: 包装后的函数，相同参数将直接返回缓存值。
    """
    _cache = {}
    @functools.wraps(func)
    def wrapper(*args):
        """包装函数，负责缓存命中与写入。"""
        if args in _cache:
            print(f"  💾 缓存命中: {args}")
            return _cache[args]
        result = func(*args)
        _cache[args] = result
        print(f"  📝 缓存写入: {args}")
        return result
    return wrapper


def log_call(func):
    """日志装饰器，打印函数调用参数与返回值。

    Args:
        func (callable): 被装饰的函数。

    Returns:
        callable: 包装后的函数。
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        """包装函数，负责打印调用信息。"""
        print(f"  📞 调用 {func.__name__}({args}, {kwargs})")
        result = func(*args, **kwargs)
        print(f"  📤 返回 {result}")
        return result
    return wrapper


# 使用装饰器的示例类
class DataProcessor:
    """数据处理类，演示装饰器的实际应用场景。"""

    @log_call
    @cache_result
    def heavy_computation(self, n):
        """模拟耗时计算（累加 1 到 n）。

        Args:
            n (int): 累加上限（包含）。

        Returns:
            int: 累加结果。
        """
        time.sleep(0.5)
        return sum(range(1, n + 1))

    @retry(max_attempts=3, delay=0.5)
    def unreliable_operation(self, should_fail=True):
        """模拟不稳定的网络/IO 操作。

        Args:
            should_fail (bool, optional): 是否模拟失败，默认为 True。

        Returns:
            str: 操作成功时返回的字符串。

        Raises:
            ConnectionError: 当 should_fail 为 True 时抛出。
        """
        if should_fail:
            raise ConnectionError("网络连接失败")
        return "成功!"


def main():
    """运行装饰器模式演示。

    演示内容包括：
    - cache_result 缓存装饰器
    - retry 重试装饰器
    - log_call 日志装饰器
    - 多个装饰器的组合使用
    """
    print("=" * 40)
    print("Demo 10: Decorator Patterns")
    print("=" * 40)

    processor = DataProcessor()

    print("\n--- 缓存装饰器 ---")
    print(f"结果: {processor.heavy_computation(100)}")
    print(f"结果: {processor.heavy_computation(100)}")  # 缓存命中
    print(f"结果: {processor.heavy_computation(200)}")

    print("\n--- 重试装饰器 ---")
    try:
        processor.unreliable_operation(should_fail=True)
    except Exception as e:
        print(f"  ❌ 最终失败: {e}")

    print("\n--- 组合装饰器 ---")
    @log_call
    @cache_result
    def multiply(a, b):
        """计算两个数的乘积。

        Args:
            a (int | float): 乘数。
            b (int | float): 被乘数。

        Returns:
            int | float: 乘积结果。
        """
        return a * b

    print(f"结果: {multiply(6, 7)}")
    print(f"结果: {multiply(6, 7)}")  # 缓存命中


if __name__ == "__main__":
    main()
