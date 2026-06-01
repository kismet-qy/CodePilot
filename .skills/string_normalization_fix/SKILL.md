# String Normalization Fix

通用字符串清洗 / 归一化修复 skill。适用于 slug generation、whitespace handling、separator normalization、leading/trailing character stripping 等字符串处理 bug。

## 适用范围

- slug / slugify 函数中的分隔符处理（如 leading/trailing separator、duplicate separator collapse）
- 字符串前后空白去除（strip / trim 行为不正确）
- 特殊字符替换后产生多余分隔符
- Unicode 字符归一化后的边界问题
- 大小写转换后的字符串处理问题
