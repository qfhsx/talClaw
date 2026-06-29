# Python Demo 脚本集合

本目录包含 10 个 Python 基础到进阶的 demo 脚本，涵盖 Python 核心语法和常用特性。

## 脚本列表

| 编号 | 文件名 | 主题 | 说明 |
|------|--------|------|------|
| 01 | `01_hello_world.py` | Hello World & 变量 | 基础输出、变量类型、字符串格式化 |
| 02 | `02_data_structures.py` | 数据结构 | List、Dict、Set、Tuple、列表推导式 |
| 03 | `03_functions.py` | 函数 | 定义、参数、Lambda、装饰器 |
| 04 | `04_class_oop.py` | 面向对象 | 类、继承、多态、Property |
| 05 | `05_file_io.py` | 文件读写 | txt、json、csv 读写操作 |
| 06 | `06_exception.py` | 异常处理 | try/except/finally、自定义异常 |
| 07 | `07_iterator_generator.py` | 迭代器与生成器 | 自定义迭代器、yield、生成器表达式 |
| 08 | `08_async_demo.py` | 异步编程 | asyncio、并发、任务创建 |
| 09 | `09_requests_demo.py` | HTTP 请求 | requests 库使用示例（含模拟） |
| 10 | `10_decorator_pattern.py` | 装饰器模式 | 重试、缓存、日志装饰器 |

## 快速运行

```bash
# 运行单个脚本
python pyDemo/01_hello_world.py

# 运行所有脚本
for f in pyDemo/0*.py; do echo "=== Running $f ==="; python "$f"; echo; done
```

## 环境要求

- Python 3.8+
- 无需额外依赖（纯标准库）
