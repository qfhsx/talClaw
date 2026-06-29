#!/usr/bin/env python3
"""
Demo 6: 异常处理 - try/except/finally/else
"""


class ValidationError(Exception):
    """自定义验证异常，用于表示业务逻辑校验失败。"""
    pass


def divide(a, b):
    """执行安全除法，捕获常见异常。

    Args:
        a (int | float): 被除数。
        b (int | float): 除数。

    Returns:
        float | None: 除法结果；若发生异常则返回 None。
    """
    try:
        result = a / b
    except ZeroDivisionError:
        print("  ❌ 不能除以零!")
        return None
    except TypeError:
        print("  ❌ 参数类型错误!")
        return None
    else:
        print(f"  ✅ 计算成功: {result}")
        return result
    finally:
        print("  📝 除法操作结束")


def validate_age(age):
    """验证年龄值是否合法。

    Args:
        age: 待验证的年龄值。

    Returns:
        bool: 验证通过返回 True。

    Raises:
        TypeError: 当 age 不是整数时抛出。
        ValidationError: 当年龄不在 0-150 范围内时抛出。
    """
    if not isinstance(age, int):
        raise TypeError("年龄必须是整数")
    if age < 0 or age > 150:
        raise ValidationError("年龄必须在 0-150 之间")
    return True


def main():
    """运行异常处理演示。

    演示内容包括：
    - try/except/else/finally 的完整结构
    - 多个 except 分支捕获不同类型异常
    - 自定义异常类的定义与抛出
    - with 语句与上下文管理器
    """
    print("=" * 40)
    print("Demo 6: Exception Handling")
    print("=" * 40)

    print("\n--- 基础异常处理 ---")
    divide(10, 2)
    divide(10, 0)
    divide("10", 2)

    print("\n--- 自定义异常 ---")
    test_ages = [25, -5, 200, "abc"]
    for age in test_ages:
        try:
            validate_age(age)
            print(f"  ✅ 年龄 {age} 有效")
        except ValidationError as e:
            print(f"  ❌ 验证失败: {e}")
        except TypeError as e:
            print(f"  ❌ 类型错误: {e}")

    print("\n--- with 语句 (上下文管理器) ---")
    try:
        with open("pyDemo/output/demo.txt", "r", encoding="utf-8") as f:
            print(f"  文件内容: {f.read().strip()}")
    except FileNotFoundError:
        print("  ❌ 文件不存在")


if __name__ == "__main__":
    main()
