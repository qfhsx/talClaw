#!/usr/bin/env python3
"""
Demo 4: 面向对象编程 - 类、继承、多态
"""


class Animal:
    """动物基类，定义所有动物的通用接口。"""

    def __init__(self, name):
        """初始化动物实例。

        Args:
            name (str): 动物的名字。
        """
        self.name = name

    def speak(self):
        """发出叫声。

        Raises:
            NotImplementedError: 子类必须重写此方法。
        """
        raise NotImplementedError("子类必须实现 speak 方法")

    def info(self):
        """返回动物的基本信息。

        Returns:
            str: 包含动物名字的描述字符串。
        """
        return f"我是 {self.name}"


class Dog(Animal):
    """狗类，继承自 Animal。"""

    def __init__(self, name, breed):
        """初始化狗实例。

        Args:
            name (str): 狗的名字。
            breed (str): 狗的品种。
        """
        super().__init__(name)
        self.breed = breed

    def speak(self):
        """狗叫。

        Returns:
            str: 狗的叫声描述。
        """
        return f"{self.name} 说: 汪汪!"

    def info(self):
        """返回狗的详细信息（包含品种）。

        Returns:
            str: 包含名字和品种的描述字符串。
        """
        base = super().info()
        return f"{base}, 品种: {self.breed}"


class Cat(Animal):
    """猫类，继承自 Animal。"""

    def speak(self):
        """猫叫。

        Returns:
            str: 猫的叫声描述。
        """
        return f"{self.name} 说: 喵喵~"


# 类方法与静态方法
class MathUtils:
    """数学工具类，演示类方法与静态方法。"""

    PI = 3.14159
    """float: 圆周率近似值。"""

    @classmethod
    def circle_area(cls, radius):
        """计算圆的面积。

        Args:
            radius (float): 圆的半径。

        Returns:
            float: 圆的面积。
        """
        return cls.PI * radius ** 2

    @staticmethod
    def is_even(n):
        """判断一个整数是否为偶数。

        Args:
            n (int): 待判断的整数。

        Returns:
            bool: 是偶数返回 True，否则返回 False。
        """
        return n % 2 == 0


# 属性装饰器
class Temperature:
    """温度类，演示 @property 的 getter 与 setter。"""

    def __init__(self, celsius=0):
        """初始化温度实例。

        Args:
            celsius (float, optional): 初始摄氏温度，默认为 0。
        """
        self._celsius = celsius

    @property
    def celsius(self):
        """float: 摄氏温度。"""
        return self._celsius

    @celsius.setter
    def celsius(self, value):
        """设置摄氏温度。

        Args:
            value (float): 新的摄氏温度。

        Raises:
            ValueError: 当温度低于绝对零度时抛出。
        """
        if value < -273.15:
            raise ValueError("温度不能低于绝对零度")
        self._celsius = value

    @property
    def fahrenheit(self):
        """float: 华氏温度（只读，自动转换）。"""
        return self._celsius * 9 / 5 + 32


def main():
    """运行面向对象编程演示。

    演示内容包括：
    - 类的继承与多态
    - 类方法 (@classmethod) 与静态方法 (@staticmethod)
    - @property 的 getter / setter
    """
    print("=" * 40)
    print("Demo 4: OOP")
    print("=" * 40)

    print("\n--- 继承与多态 ---")
    dog = Dog("旺财", "金毛")
    cat = Cat("咪咪")

    animals = [dog, cat]
    for animal in animals:
        print(animal.info())
        print(animal.speak())

    print("\n--- 类方法 / 静态方法 ---")
    print(f"圆面积 (r=5): {MathUtils.circle_area(5):.2f}")
    print(f"10 是偶数? {MathUtils.is_even(10)}")

    print("\n--- Property ---")
    t = Temperature(25)
    print(f"摄氏度: {t.celsius}°C")
    print(f"华氏度: {t.fahrenheit:.1f}°F")
    t.celsius = 100
    print(f"更新后: {t.celsius}°C = {t.fahrenheit:.1f}°F")


if __name__ == "__main__":
    main()
