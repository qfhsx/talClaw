#!/usr/bin/env python3
"""
Demo 8: 异步编程 - asyncio
"""
import asyncio
import time


async def fetch_data(name, delay):
    """模拟异步 IO 操作（如网络请求）。

    Args:
        name (str): 任务名称，用于标识。
        delay (float): 模拟延迟时间（秒）。

    Returns:
        str: 模拟返回的数据标识。
    """
    print(f"  🚀 [{name}] 开始获取数据...")
    await asyncio.sleep(delay)
    print(f"  ✅ [{name}] 数据获取完成 (耗时 {delay}s)")
    return f"{name}_data"


async def main():
    """运行 asyncio 异步编程演示。

    演示内容包括：
    - 顺序 await 执行
    - asyncio.gather 并发执行
    - asyncio.create_task 创建后台任务
    """
    print("=" * 40)
    print("Demo 8: Asyncio")
    print("=" * 40)

    # 顺序执行
    print("\n--- 顺序执行 ---")
    start = time.time()
    await fetch_data("A", 1)
    await fetch_data("B", 1)
    print(f"  总耗时: {time.time() - start:.2f}s")

    # 并发执行
    print("\n--- 并发执行 (gather) ---")
    start = time.time()
    results = await asyncio.gather(
        fetch_data("C", 1),
        fetch_data("D", 1),
        fetch_data("E", 1),
    )
    print(f"  结果: {results}")
    print(f"  总耗时: {time.time() - start:.2f}s")

    # 创建任务
    print("\n--- 创建任务 (create_task) ---")
    start = time.time()
    task1 = asyncio.create_task(fetch_data("X", 1))
    task2 = asyncio.create_task(fetch_data("Y", 1))

    # 在这里可以做其他事情...
    print("  💡 任务已创建，可以做其他事情...")

    result1 = await task1
    result2 = await task2
    print(f"  结果: {result1}, {result2}")
    print(f"  总耗时: {time.time() - start:.2f}s")


if __name__ == "__main__":
    asyncio.run(main())
